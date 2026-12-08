# Least-privilege role for the twin evaluation workflow.
# PR runs cannot use the deploy role (its trust only allows main), and they
# should not: this role can only call Bedrock, read the Lambda's settings,
# query the RAG index and write the public evals/ reports.

locals {
  github_repo     = "${var.github_owner}/digital-twin"
  github_oidc_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"
  eval_role_name  = "${local.name_prefix}-github-eval"
}

resource "aws_iam_role" "github_eval" {
  name = local.eval_role_name
  tags = local.common_tags

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Federated = local.github_oidc_arn }
        Action    = "sts:AssumeRoleWithWebIdentity"
        Condition = {
          StringEquals = {
            "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          }
          StringLike = {
            # Same-repo PRs and main only. GitHub gives fork PRs no OIDC token.
            "token.actions.githubusercontent.com:sub" = [
              "repo:${local.github_repo}:pull_request",
              "repo:${local.github_repo}:ref:refs/heads/main",
            ]
          }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "github_eval" {
  name = local.eval_role_name
  role = aws_iam_role.github_eval.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "TwinAndJudgeModels"
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream", "bedrock:Converse", "bedrock:ConverseStream"]
        Resource = "*"
      },
      {
        Sid      = "ReadLambdaSettings"
        Effect   = "Allow"
        Action   = ["lambda:GetFunctionConfiguration"]
        Resource = aws_lambda_function.api.arn
      },
      {
        Sid      = "QueryCareerIndex"
        Effect   = "Allow"
        Action   = ["s3vectors:QueryVectors", "s3vectors:GetVectors"]
        Resource = [aws_s3vectors_vector_bucket.rag.vector_bucket_arn, aws_s3vectors_index.rag.index_arn]
      },
      {
        Sid      = "PublishEvalReports"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${aws_s3_bucket.frontend.arn}/evals/*"
      }
    ]
  })
}
