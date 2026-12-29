# Setting up Smokesignal

## 1. Local mode: free, no AWS account

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python check.py sample_data/product_reviews_us.json --local
```

On macOS or Linux, `bash setup.sh` does the first three steps and checks for Chrome.

For the web page, also install [Chrome](https://www.google.com/chrome/), then:

```bash
SMOKESIGNAL_LOCAL=1 python app.py                      # macOS, Linux
$env:SMOKESIGNAL_LOCAL = "1"; python app.py            # Windows PowerShell
```

Open http://localhost:5000. The matching ChromeDriver is downloaded by Selenium on first use.

## 2. With the AI models and email alerts

**This costs money**: about $0.004 per product, by list prices.

1. In the AWS console, open Amazon Bedrock in `us-east-1` and make sure your account can use `amazon.nova-micro-v1:0` and `us.anthropic.claude-haiku-4-5-20251001-v1:0`.
2. Create the alert topic, alarms and a restricted user:

   ```bash
   aws cloudformation create-stack \
     --stack-name review-intel-infra \
     --template-body file://infra/cloudformation.yaml \
     --parameters ParameterKey=AlertEmail,ParameterValue="you@example.com" \
     --capabilities CAPABILITY_NAMED_IAM
   aws cloudformation wait stack-create-complete --stack-name review-intel-infra
   aws cloudformation describe-stacks --stack-name review-intel-infra --query "Stacks[0].Outputs"
   ```

3. Click the link in the "Subscription Confirmation" email. Without that, no alerts arrive.
4. Create a key for the restricted user and save it in a profile:

   ```bash
   aws iam create-access-key --user-name review-intel-deployer
   aws configure --profile smokesignal
   ```

5. Put the settings in a file called `.env` in this folder:

   ```
   AWS_PROFILE=smokesignal
   SNS_TOPIC_ARN=<SNSTopicArn from step 2>
   DAILY_BUDGET_USD=1.00
   ```

6. Run `python app.py`, or `python check.py reviews.csv`.

To add another address for alerts:

```bash
aws sns subscribe --topic-arn <SNSTopicArn> --protocol email --notification-endpoint someone@example.com
```

## 3. Removing it

```bash
aws iam list-access-keys --user-name review-intel-deployer
aws iam delete-access-key --user-name review-intel-deployer --access-key-id <id>
aws cloudformation delete-stack --stack-name review-intel-infra
```

The key must go first, or the user cannot be deleted. This also deletes the alert list and the log group.

## If something goes wrong

| You see | Why | What to do |
|:--|:--|:--|
| "Assessed by the word rules, not AI" | The reason is given beside it | For AWS problems, check the profile and model access |
| "No email sent (SNS_TOPIC_ARN is not set)" | Step 5 is missing | Add it to `.env` and restart |
| "Could not fetch reviews" | Chrome is missing or would not start | Install or update Chrome |
| "No reviews found on product page" | The page showed none, or Amazon blocked the request | Use `check.py` with a file of reviews |
| Old results | They are kept for the day | Delete the `results_` file in `.cache/`. The `spend_` file holds today's spending |
| Port 5000 is in use | Another program has it | `PORT=5001 python app.py` |
