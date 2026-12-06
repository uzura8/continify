import os

WATCHED_LIST_FIELDS = (
    'postStatus',
    'publishAt',
    'isHiddenInList',
    'slug',
    'title',
    'images',
    'categorySlug',
    'categoryPath',
    'statusPublishAt',
)

def content_delivery_mode():
    return os.environ.get('CONTENT_DELIVERY_MODE', 'api')


def is_json_delivery_mode():
    return content_delivery_mode() == 'json'


def is_public_route_blocked(path, mode, app_root=None):
    if mode != 'json':
        return False
    root = (app_root or '').rstrip('/')
    admin = f'{root}/admin' if root else '/admin'
    normalized = path or '/'
    if len(normalized) > 1 and normalized.endswith('/'):
        normalized = normalized.rstrip('/')
    if normalized == admin or normalized.startswith(admin + '/'):
        return False
    return True


def all_list_key(service_id):
    return f'posts/{service_id}/lists/all.json'


def category_list_key(service_id, category_slug):
    return f'posts/{service_id}/lists/categories/{category_slug}.json'


def tag_list_key(service_id, tag_id):
    return f'posts/{service_id}/lists/tags/{tag_id}.json'


def category_ids_from_path(category_path):
    if not category_path:
        return []
    return [part for part in str(category_path).split('#') if part and part != '0']


def is_list_visible(post):
    if not post:
        return False
    if post.get('postStatus') != 'publish':
        return False
    if post.get('isHiddenInList'):
        return False
    status_key = post.get('statusPublishAt') or ''
    return status_key.startswith('publish#')


def list_fields_changed(old, new):
    if not old or not new:
        return True
    for key in WATCHED_LIST_FIELDS:
        if old.get(key) != new.get(key):
            return True
    return False


def membership_keys(post, tag_ids, category_slugs):
    if not is_list_visible(post):
        return set()
    service_id = post.get('serviceId')
    if not service_id:
        return set()
    keys = {all_list_key(service_id)}
    for slug in category_slugs or []:
        if slug:
            keys.add(category_list_key(service_id, slug))
    for tag_id in tag_ids or []:
        if tag_id:
            keys.add(tag_list_key(service_id, tag_id))
    return keys


def affected_list_keys(old, new, old_tag_ids=(), new_tag_ids=(),
                       old_category_slugs=(), new_category_slugs=()):
    old_tag_ids = list(old_tag_ids or [])
    new_tag_ids = list(new_tag_ids or [])
    old_category_slugs = list(old_category_slugs or [])
    new_category_slugs = list(new_category_slugs or [])
    if old is not None and new is not None:
        if not list_fields_changed(old, new) and set(old_tag_ids) == set(new_tag_ids):
            return set()
    keys = set()
    if old is not None:
        keys |= membership_keys(old, old_tag_ids, old_category_slugs)
    if new is not None:
        keys |= membership_keys(new, new_tag_ids, new_category_slugs)
    return keys


def _category_summary(category):
    if not isinstance(category, dict):
        return None
    summary = {}
    if category.get('slug'):
        summary['slug'] = category['slug']
    if category.get('label'):
        summary['label'] = category['label']
    return summary or None


def _tag_summaries(tags):
    if not tags:
        return []
    summaries = []
    for tag in tags:
        if not isinstance(tag, dict):
            continue
        item = {}
        if tag.get('tagId'):
            item['tagId'] = tag['tagId']
        if tag.get('label'):
            item['label'] = tag['label']
        if item:
            summaries.append(item)
    return summaries


def to_list_item(post):
    return {
        'postId': post.get('postId'),
        'slug': post.get('slug'),
        'title': post.get('title'),
        'publishAt': post.get('publishAt'),
        'updatedAt': post.get('updatedAt'),
        'categorySlug': post.get('categorySlug'),
        'category': _category_summary(post.get('category')),
        'tags': _tag_summaries(post.get('tags')),
        'images': post.get('images') or [],
    }


def sort_list_items(items):
    return sorted(items, key=lambda item: item.get('publishAt') or '', reverse=True)


def build_list_document(items):
    return {'items': sort_list_items(items)}


def list_file_action(items):
    return 'delete' if not items else 'upload'


def post_snapshot(post):
    if not post:
        return None
    keys = (
        'serviceId', 'postId', 'postStatus', 'publishAt', 'isHiddenInList',
        'slug', 'title', 'images', 'categorySlug', 'categoryPath',
        'statusPublishAt', 'updatedAt',
    )
    return {key: post.get(key) for key in keys if key in post}
