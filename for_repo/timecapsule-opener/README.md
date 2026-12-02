# timecapsule-opener

AWS Lambda (Python 3.13) of the TimeCapsule project. EventBridge Scheduler calls it every minute.
It opens the capsules whose `open_at` has passed, adds an "is now open" row to `notifications`
and returns the list of opened capsules. The Lambda destination (OnSuccess) sends this result to
the SNS topic `timecapsule-dev-events`; the e-mail subscription of the topic filters on the message
body (`count > 0`). The format is described in `docs/events.md` of the app repository.

* Handler: `handler.lambda_handler`
* Settings (Lambda environment variables, never commit values): `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
* The function runs in the VPC (private subnets, security group `timecapsule-dev-lambda-sg`)
* Build: `pip install -r requirements.txt -t package/ && cp handler.py package/ && cd package && zip -r ../opener.zip .`
