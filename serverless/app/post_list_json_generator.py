import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import ClientError

from app.aws_s3_handler import AwsS3Handler
from app.common.date import utc_iso
from app.common.decimal_encoder import DecimalEncoder
from app.common.log import init_logger
from app.content_delivery import (
    affected_list_keys,
    all_list_key,
    build_list_document,
    category_ids_from_path,
    category_list_key,
    is_json_delivery_mode,
    is_list_visible,
    list_fields_changed,
    list_file_action,
    post_snapshot,
    tag_list_key,
    to_list_item,
)
from app.models.dynamodb import Category, Post, PostTag, Service, SiteConfig

MEDIA_S3_BUCKET_NAME = os.environ.get('MEDIA_S3_BUCKET_NAME')
MEDIA_DISTRIBUTION_ID = os.environ.get('MEDIA_DISTRIBUTION_ID')
LOCK_STALE_SECONDS = 120

logger = init_logger()
_deserializer = TypeDeserializer()


def deserialize_image(image):
    if not image:
        return None
    return {key: _deserializer.deserialize(value) for key, value in image.items()}


def function_name():
    name = os.environ.get('POST_LIST_JSON_FUNCTION_NAME')
    if name:
        return name
    prefix = os.environ.get('PRJ_PREFIX', '')
    return f'{prefix}-postListJsonGenerator'


def schedule(payload):
    if not is_json_delivery_mode():
        return
    try:
        boto3.client('lambda').invoke(
            FunctionName=function_name(),
            InvocationType='Event',
            Payload=json.dumps(payload, cls=DecimalEncoder).encode('utf-8'),
        )
    except Exception:
        logger.exception('post_list_json_generator.schedule failed')


def schedule_post_list_rebuild(service_id, old_post, new_post, old_tag_ids, new_tag_ids):
    schedule({
        'action': 'rebuildPost',
        'serviceId': service_id,
        'old': post_snapshot(old_post),
        'new': post_snapshot(new_post),
        'oldTagIds': list(old_tag_ids or []),
        'newTagIds': list(new_tag_ids or []),
    })


def schedule_category_slug_change(service_id, old_slug, new_slug):
    if not old_slug or not new_slug or old_slug == new_slug:
        return
    schedule({
        'action': 'renameCategory',
        'serviceId': service_id,
        'oldSlug': old_slug,
        'newSlug': new_slug,
    })


@contextmanager
def service_lock(service_id):
    name = f'postListJsonLock#{service_id}'
    table = SiteConfig.get_table()
    now = utc_iso(False, True)
    stale_dt = datetime.now(timezone.utc) - timedelta(seconds=LOCK_STALE_SECONDS)
    stale = utc_iso(False, True, stale_dt)
    acquired = False
    for attempt in range(5):
        try:
            table.put_item(
                Item={'configName': name, 'configVal': '1', 'updatedAt': now},
                ConditionExpression='attribute_not_exists(configName) OR updatedAt < :stale',
                ExpressionAttributeValues={':stale': stale},
            )
            acquired = True
            break
        except ClientError as e:
            code = e.response.get('Error', {}).get('Code')
            if code != 'ConditionalCheckFailedException':
                raise
            time.sleep(0.2 * (attempt + 1))
    if not acquired:
        raise RuntimeError('post list json lock busy | %s' % service_id)
    try:
        yield
    finally:
        table.delete_item(Key={'configName': name})


class PostListJsonGenerator:
    def __init__(self):
        self.s3handler = AwsS3Handler(MEDIA_S3_BUCKET_NAME, MEDIA_DISTRIBUTION_ID)
        self._categories_by_id = {}
        self._categories_by_slug = {}

    def category_slugs(self, post):
        if not post:
            return []
        slugs = []
        for cate_id in category_ids_from_path(post.get('categoryPath')):
            cate = self._category_by_id(cate_id)
            if cate and cate.get('slug'):
                slugs.append(cate['slug'])
        if not slugs and post.get('categorySlug'):
            slugs.append(post['categorySlug'])
        return slugs

    def tag_ids_for_post(self, post_id):
        if not post_id:
            return []
        rows = PostTag.get_all_by_post_id(post_id, False, False)
        return [row['tagId'] for row in rows if row.get('tagId')]

    def write_keys(self, service_id, keys):
        if not keys:
            return
        with service_lock(service_id):
            for key in sorted(keys):
                self._write_key(service_id, key)

    def backfill(self):
        services = Service.scan_all()
        for service in services:
            service_id = service.get('serviceId')
            if not service_id:
                continue
            self._backfill_service(service_id)
        return 'Success'

    def _backfill_service(self, service_id):
        posts = self._published_posts(service_id)
        keys = {all_list_key(service_id)}
        tag_ids = set()
        for post in posts:
            for slug in self.category_slugs(post):
                keys.add(category_list_key(service_id, slug))
            for tag_id in self.tag_ids_for_post(post.get('postId')):
                tag_ids.add(tag_id)
                keys.add(tag_list_key(service_id, tag_id))
        self.write_keys(service_id, keys)
        prefix = f'posts/{service_id}/lists/'
        for obj in self.s3handler.get_list_by_dir(prefix):
            key = obj.get('Key')
            if key and key not in keys:
                self.s3handler.delete(key)

    def _write_key(self, service_id, key):
        posts = [
            post for post in self.load_list_posts(service_id, key)
            if is_list_visible(post)
        ]
        items = [to_list_item(self.enrich_post(post)) for post in posts]
        if list_file_action(items) == 'delete':
            self.s3handler.delete(key)
            logger.info('post_list_json_generator: deleted | %s', key)
            return
        body = json.dumps(build_list_document(items), cls=DecimalEncoder)
        self.s3handler.upload(body, key, 'application/json')
        logger.info('post_list_json_generator: uploaded | %s', key)

    def load_list_posts(self, service_id, key):
        kind, ident = _key_kind(key)
        if kind == 'all':
            posts = self._published_posts(service_id)
        elif kind == 'category':
            posts = self._posts_for_category(service_id, ident)
        elif kind == 'tag':
            posts = self._posts_for_tag(service_id, ident)
        else:
            return []
        return [post for post in posts if post.get('serviceId', service_id) == service_id]

    def enrich_post(self, post):
        item = dict(post)
        slug = item.get('categorySlug')
        if slug:
            cate = self._category_by_slug(item.get('serviceId'), slug)
            if cate:
                item['category'] = {'slug': cate.get('slug'), 'label': cate.get('label')}
        item['tags'] = PostTag.get_all_by_post_id(item.get('postId'), True, True)
        return item

    def _published_posts(self, service_id):
        return _query_all(
            Post,
            {'serviceId': service_id, 'statusPublishAt': 'publish'},
            'statusPublishAtGsi',
        )

    def _posts_for_category(self, service_id, category_slug):
        cate = self._category_by_slug(service_id, category_slug)
        if not cate:
            return []
        parent_path = str(cate.get('parentPath') or '0')
        cate_id = str(cate.get('id'))
        cate_path = '#'.join([parent_path, cate_id])
        status_path = '_'.join(['publish', cate_path])
        return _query_all(
            Post,
            {'serviceId': service_id, 'statusCategoryPathPublishAt': status_path},
            'statusCategoryPathPublishAtGsi',
        )

    def _posts_for_tag(self, service_id, tag_id):
        rows = _query_all(
            PostTag,
            {'tagId': tag_id, 'statusPublishAt': 'publish'},
            'postsByTagGsi',
        )
        keys = [{'postId': row['postId']} for row in rows if row.get('postId')]
        posts = []
        for index in range(0, len(keys), 100):
            chunk = keys[index:index + 100]
            if chunk:
                posts.extend(Post.batch_get_items(chunk))
        return [post for post in posts if post.get('serviceId') == service_id]

    def _category_by_id(self, cate_id):
        if cate_id in self._categories_by_id:
            return self._categories_by_id[cate_id]
        cate = Category.get_one_by_id(int(cate_id), False)
        self._categories_by_id[cate_id] = cate
        return cate

    def _category_by_slug(self, service_id, slug):
        cache_key = (service_id, slug)
        if cache_key in self._categories_by_slug:
            return self._categories_by_slug[cache_key]
        cate = Category.get_one_by_slug(service_id, slug, False, False, False, False)
        self._categories_by_slug[cache_key] = cate
        return cate


def _key_kind(key):
    parts = key.split('/')
    if len(parts) == 4 and parts[3] == 'all.json':
        return 'all', None
    if len(parts) == 5 and parts[3] == 'categories' and parts[4].endswith('.json'):
        return 'category', parts[4][:-5]
    if len(parts) == 5 and parts[3] == 'tags' and parts[4].endswith('.json'):
        return 'tag', parts[4][:-5]
    return None, None


def _query_all(model, keys, index):
    items = []
    pager = None
    while True:
        params = {'count': 100, 'order': 'desc'}
        if pager:
            params['pagerKey'] = pager
        res = model.get_all_pager_new(keys, params, index, True, 'begins_with')
        items.extend(res.get('items') or [])
        pager = res.get('pagerKey')
        if not pager:
            break
    return items


def _stream_targets(generator, record):
    name = record.get('eventName')
    if name not in ('INSERT', 'MODIFY', 'REMOVE'):
        return None, set()
    new_image = deserialize_image((record.get('dynamodb') or {}).get('NewImage'))
    old_image = deserialize_image((record.get('dynamodb') or {}).get('OldImage'))
    current = new_image or old_image
    if not current:
        return None, set()
    if name == 'MODIFY' and not list_fields_changed(old_image, new_image):
        return current.get('serviceId'), set()
    post_id = current.get('postId')
    tag_ids = generator.tag_ids_for_post(post_id)
    if name == 'INSERT':
        old_image = None
        old_tags = []
        new_tags = tag_ids
    elif name == 'REMOVE':
        new_image = None
        old_tags = tag_ids
        new_tags = []
    else:
        old_tags = tag_ids
        new_tags = tag_ids
    keys = affected_list_keys(
        old_image,
        new_image,
        old_tags,
        new_tags,
        generator.category_slugs(old_image),
        generator.category_slugs(new_image),
    )
    return current.get('serviceId'), keys


def handler(event=None, context=None):
    logger.info('START: post_list_json_generator.handler')
    if not is_json_delivery_mode():
        logger.info('Skipped: content delivery mode is not json')
        return 'Skipped'

    generator = PostListJsonGenerator()
    if not event:
        return 'Success'

    action = event.get('action')
    if action == 'backfill':
        return generator.backfill()
    if action == 'rebuildPost':
        old = event.get('old')
        new = event.get('new')
        keys = affected_list_keys(
            old,
            new,
            event.get('oldTagIds'),
            event.get('newTagIds'),
            generator.category_slugs(old),
            generator.category_slugs(new),
        )
        generator.write_keys(event.get('serviceId'), keys)
        return 'Success'
    if action == 'renameCategory':
        service_id = event.get('serviceId')
        new_key = category_list_key(service_id, event.get('newSlug'))
        old_key = category_list_key(service_id, event.get('oldSlug'))
        generator.write_keys(service_id, {new_key})
        if old_key != new_key:
            generator.s3handler.delete(old_key)
        return 'Success'

    if 'Records' not in event:
        return 'Success'

    grouped = {}
    err_cnt = 0
    for record in event['Records']:
        try:
            service_id, keys = _stream_targets(generator, record)
            if service_id and keys:
                grouped.setdefault(service_id, set()).update(keys)
        except Exception:
            logger.exception('post_list_json_generator stream record failed')
            err_cnt += 1

    for service_id, keys in grouped.items():
        try:
            generator.write_keys(service_id, keys)
        except Exception:
            logger.exception('post_list_json_generator write failed | %s', service_id)
            err_cnt += 1

    return 'Success' if not err_cnt else 'END: post_list_json_generator.handler: Error'
