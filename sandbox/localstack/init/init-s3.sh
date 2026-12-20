#!/bin/bash

set -e

echo "Initializing S3 Sandbox..."

awslocal s3 mb s3://ai-sandbox-test

echo "S3 Sandbox initialization completed."