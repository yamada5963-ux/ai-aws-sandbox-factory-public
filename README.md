# AI AWS Sandbox Factory

LocalStackとDockerを使用して、AWS S3・EC2の操作を体験できる開発用Sandboxです。

実際のAWSアカウントに接続せず、GitHub Codespaces上でAWSの操作を検証できます。

## 1. 主な機能

### AWS環境管理
- LocalStackの起動・停止・状態確認
- S3・EC2 APIの利用

### S3管理
- S3バケット一覧
- ファイル一覧
- ファイルアップロード
- サンプルindex.htmlのダウンロード
- S3に保存したHTMLのプレビュー

### EC2管理
- EC2インスタンス作成
- インスタンス一覧表示
- 起動・停止・終了
- Instance IDによるUbuntuコンテナ連動
- EC2とUbuntuの状態比較

### Linux OS操作
- Ubuntu 24.04
- OS情報表示
- カーネル情報
- メモリ情報
- ディスク使用量
- ファイル一覧
- 許可されたLinuxコマンドの実行

## 2. システム構成

| 機能 | 使用技術 |
|---|---|
| Web画面 | Python / Streamlit |
| AWS API | LocalStack Community |
| S3 | LocalStack S3 |
| EC2管理 | LocalStack EC2 API |
| Linux実行 | Ubuntu 24.04 Dockerコンテナ |
| 開発環境 | GitHub Codespaces |

### EC2について

本ツールのEC2はLocalStackのAPIエミュレーションです。

EC2 Instance IDに対応するUbuntuコンテナをDockerで起動し、
アプリケーション側で状態を連動させています。

実際のAWS EC2仮想マシンではありません。

## 3. 利用に必要なもの

- GitHubアカウント
- GitHub Codespacesを利用できること
- Dockerが動作する開発環境

## 4. Codespacesでの起動方法

1. GitHubでリポジトリをコピーします。
2. Codespacesを作成します。
3. ターミナルで以下を実行します。

```bash
python -m pip install -r requirements.txt
```

4. Streamlitを起動します。

```bash
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

5. Codespacesのポート画面から8501番ポートを開きます。

## 5. AWS環境の起動

「① AWS環境管理」でLocalStackを起動します。

## 6. S3動作確認

1. サンプルindex.htmlをダウンロード
2. S3へアップロード
3. ファイル一覧を確認
4. HTMLプレビューを実行

## 7. EC2・Ubuntu動作確認

1. EC2インスタンスを作成
2. Instance IDを確認
3. Ubuntuコンテナが作成されたことを確認
4. EC2停止・起動を実行
5. Ubuntuコンテナの連動を確認
6. Linux OS情報・システム情報を取得

## 8. セキュリティ上の注意

- 学習・検証用途のPoCです。
- 実際のAWSアカウントには接続しません。
- 8501番ポートはPrivateで利用してください。
- 個人情報や機密情報を入力しないでください。
- 任意のLinuxコマンド実行は許可していません。
- Codespacesの利用料金や利用枠に注意してください。

## 9. 制約事項

- Windows OSは未対応
- 実際のAWS EC2仮想マシンではない
- LocalStackとDockerの状態は別管理
- 状態不一致の自動修復は未実装
- 利用者認証は未実装

## 10. 開発目的

既存のAI Dev Sandbox Factory Publicと比較し、
AWS環境に特化したSandbox構築・操作の有効性を検証するために作成しました。
