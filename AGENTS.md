# Continify

Headless CMS。公開 API と管理画面を備え、記事・カテゴリ・タグ・コメント・投票・お問い合わせを扱う。

## スタック

| 層 | 技術 | 場所 |
| --- | --- | --- |
| API | Python 3.15 / Flask 3 / Serverless Framework 3 | `serverless/` |
| 管理画面 / 公開 UI | Vue 3 / Vite / Vuex / vue-i18n | `frontend/` |
| インフラ | Terraform 1.7.2 / AWS provider ~> 3.74 | `terraform/`, `terraform-iam-role/` |
| データ | DynamoDB (PAY_PER_REQUEST) | `serverless/config/dynamodb/` |
| 認証 | AWS Cognito JWT (`flask-cognito`) | 管理 API |
| メディア | S3 + CloudFront + Lambda | 画像生成 / 未使用ファイル削除 |

Lambda のランタイムは `serverless/serverless.yml` の `python3.15`。フロントエンドの Node はローカルが `22.x`、GitHub Actions は現在 `20.x`。

## 構成

- 公開 API と管理 API は同じ Flask アプリ（`serverless/app/handler.py`）を使い、WSGI Lambda + API Gateway でデプロイする。ベースパスは `/api`。
- マルチテナントの単位は `serviceId`。公開 API は `Service.check_exists` で存在確認する。管理 API はさらに Cognito のロールと `AdminUserConfig.acceptServiceIds` を確認する。
- 記事本文は HTML / Markdown / JSON。公開済み記事の JSON は DynamoDB Streams（`postDetailJsonGenerator`）経由で S3 に書き出せる。
- フロントエンドは S3 + CloudFront 上の静的 SPA。実行時設定（`config.json`, `cognito-client-config.json`, `serviceConfig.json`）は CI で設定バケットから取得し、リポジトリにはコミットしない。

```
serverless/app/
  handler.py              # Flask アプリ、CORS、Cognito、blueprint 登録
  post.py / comment.py / …  # 公開 API の blueprint
  admin/                  # /admin/*（Cognito 必須）
  models/dynamodb/        # テーブルラッパー（Base）
  validators/             # Cerberus スキーマ
  common/                 # request, error, date, email など

frontend/src/
  templates/              # ページ単位のビュー
  layouts/                # MainLayout, AdminLayout
  components/{atoms,molecules,organisms}/
  api/                    # axios クライアント
  store/                  # Vuex
  i18n/translations/{en,ja}.json
```

## ローカル開発

```bash
# API
cd serverless
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd develop && docker-compose up -d   # DynamoDB Local :8000
cd .. && sls dynamodb start && sls wsgi serve   # http://127.0.0.1:5000

# Frontend
cd frontend
npm install && npm run dev
```

新しいパッケージマネージャや起動手順を作らない。各ディレクトリの既存スクリプトに従う。

## ドメインモデル

- **Service**: テナント。ほぼすべてのリソースは `serviceId` でスコープする。
- **Post**: `postId`（ULID）、`slug`、`bodyFormat`（`html` / `markdown` / `json`）、`postStatus`（`draft` / `publish`）、`publishAt`、`categorySlug`、タグ、メディア。
- **Category**: `parentPath` によるツリー。カテゴリ絞り込み一覧は `statusCategoryPathPublishAt` GSI（apiVer=2）を使う。
- **Tag / PostTag**: 多対多。タグ経由の一覧は `postsByTagGsi` を使う。
- **PostGroup**: 記事 ID の並びを持つコレクション。
- **Comment / Vote / Contact / File**: 付随機能。既存のテーブルと GSI の形を維持する。

テーブル名は `{PRJ_PREFIX}-{table_name}`。GSI と属性名は `serverless/config/dynamodb/*.yml` で定義する。YAML とモデルは同時に変更する。

## セキュリティと秘密情報

次のファイルはコミットも貼り付けもしない。

- `serverless/config/stages/*`（正本は `config/stages-sample/`）
- `serverless/config/contact/*`、`config/templates/*`
- `frontend/src/config/config.json`、`cognito-client-config.json`、`serviceConfig.json`（正本は `*.sample`）
- `terraform/terraform.tfvars`、`terraform-iam-role/terraform.tfvars`
- `.env`、AWS キー、Cognito ID、reCAPTCHA シークレット、TinyMCE キー

管理系の書き込み API は `@cognito_auth_required`、ロール用デコレータ、`check_acl_service_id` を外さない。viewer ロールは読み取り専用。

## コーディング規約

- 周囲のファイルのスタイルに合わせる。無関係な整形や型注釈の一括追加はしない。
- 既存ヘルパーを使う（`validate_params`、`InvalidUsage`、`Base` のメソッド、`@/api/*`、`$t()`）。
- ユーザー向け文言は `frontend/src/i18n/translations/en.json` と `ja.json` の両方に追加する。
- テストは `serverless/tests/` の `unittest`。フロントの lint は `frontend/` で `npm run lint`。
- `serverless/` の Python を変更したら `serverless/develop/run-unit-tests.sh` を実行し、失敗を直してから完了とする。
- 依頼がない限り README やドキュメントは追加しない。

スタック固有の規約は `.cursor/rules/` を参照する。
