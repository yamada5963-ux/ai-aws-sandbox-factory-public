# AI Dev Sandbox Factory Public

AIを活用して、開発要件に応じたDocker Sandboxを構築するデモアプリです。

Microsoft 365 Copilotなどで開発要件をJSON形式に整理し、その結果をStreamlit画面に入力して、Docker環境を構築します。

## 主な機能

- StreamlitによるWeb操作画面
- パスワード認証
- Docker Sandboxの構築・停止
- PostgreSQL環境
- FastAPI環境
- LocalStack S3環境
- Dockerネットワーク自動作成
- CPU・メモリ制限
- LocalStack S3へのファイルアップロード
- HTMLプレビュー

## 利用に必要なもの

- GitHubアカウント
- GitHub Codespacesを利用できること
- Microsoft 365 CopilotなどのAIツール（JSON生成に使用）

## 起動方法

### 1. リポジトリをコピー

GitHubでこのリポジトリを開き、ForkまたはUse this templateで自分のリポジトリにコピーしてください。

### 2. Codespacesを作成

コピーしたリポジトリで、Code → Codespaces → Create codespace on main を選択します。

初回起動時にPythonライブラリとDocker環境が準備されます。

### 3. 環境変数を設定

Codespacesのターミナルで実行します。

```bash
cp .env.example .env
nano .env
```

以下の値を、自分専用の強力なパスワードに変更してください。

```text
POSTGRES_PASSWORD=自分専用のパスワード
DEMO_PASSWORD=自分専用の別のパスワード
```

`.env` はGitHubにコミットしないでください。

### 4. Streamlitを起動

自動起動していない場合は、次を実行します。

```bash
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Codespacesの「ポート」タブで8501番ポートのURLを開きます。

### 5. ログイン

`.env` に設定した `DEMO_PASSWORD` でログインします。

## Sandbox構築方法

1. 開発要件を入力
2. CopilotなどでJSON形式に解析
3. JSONをStreamlitに貼り付け
4. AI解析結果を反映
5. 構成チェック
6. 構築を承認
7. Docker Sandboxを構築
8. 稼働状態を確認

### JSON入力例：PostgreSQL

```json
{
  "language": "Python",
  "framework": "FastAPI",
  "database": "PostgreSQL",
  "container": "Docker"
}
```

### JSON入力例：LocalStack S3

```json
{
  "language": "Python",
  "framework": "なし",
  "database": "S3",
  "container": "Docker"
}
```

## LocalStack S3動作確認

1. LocalStack環境を選択
2. Sandboxを構築
3. サンプル `index.html` をダウンロード
4. LocalStack S3へアップロード
5. S3のファイル一覧を確認
6. HTMLプレビューを実行

## セキュリティ上の注意

- 本アプリは学習・検証用です。
- 本番環境では使用しないでください。
- `.env` をGitHubへ登録しないでください。
- 個人情報や機密情報を入力しないでください。
- Docker操作が可能なため、8501番ポートはPrivateで利用してください。
- Codespacesは一定時間操作がないと停止します。
- Codespacesの利用にはGitHubの利用枠や料金が適用される場合があります。

## 公開版について

このリポジトリは、GitHub利用者が自分専用のCodespacesでSandboxを構築するための公開版です。

元の開発用リポジトリとは独立しています。

---

## Streamlitの手動起動方法

Codespacesを起動したあと、次の手順でWeb画面を表示してください。

### 1. ターミナルを開く

Codespacesの上部メニューから「ターミナル」→「新しいターミナル」を選択します。

### 2. アプリのフォルダーへ移動

```bash
cd /workspaces/ai-dev-sandbox-factory-public
```

### 3. Streamlitを起動

```bash
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

正常に起動すると、次のメッセージが表示されます。

```text
You can now view your Streamlit app in your browser.
```

### 4. Web画面を開く

1. Codespaces画面下部の「ポート」タブを選択
2. 8501番ポートの「転送されたアドレス」を選択
3. Streamlitのログイン画面を表示
4. `.env` に設定した `DEMO_PASSWORD` でログイン

### 5. アプリを停止

Streamlitを起動したターミナルで、Ctrl + Cを押します。

### 注意事項

- Streamlitを起動したターミナルは閉じないでください。
- Codespacesを停止するとStreamlitも停止します。
- Codespacesを再起動した場合は、再度手動で起動してください。
- 8501番ポートはPrivateのまま利用してください。
