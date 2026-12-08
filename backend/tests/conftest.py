import os
import sys

# Fake AWS settings so boto3 clients can be created without credentials.
# No test may reach AWS: every Bedrock / S3 Vectors call is monkeypatched.
os.environ.setdefault("AWS_DEFAULT_REGION", "eu-west-3")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ["USE_S3"] = "false"
os.environ["DISCORD_WEBHOOK_URL"] = ""

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
# resources.py opens ./data/... relative to the working directory.
os.chdir(BACKEND)
