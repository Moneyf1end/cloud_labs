# timecapsule-mailer

AWS Lambda (Python 3.13) of the TimeCapsule project. It reads `capsule.sealed` events from the SQS
queue `timecapsule-dev-mail` and writes a row to the `notifications` table of the app database
(this is the "e-mail" in the app). The event format is described in `docs/events.md` of the app repository.

* Handler: `handler.lambda_handler`
* Settings (Lambda environment variables, never commit values): `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
* Idempotency: `notifications.event_id` is UNIQUE; `INSERT ... ON CONFLICT DO NOTHING`
* The function runs in the VPC (private subnets, security group `timecapsule-dev-lambda-sg`)
* Build: `pip install -r requirements.txt -t package/ && cp handler.py package/ && cd package && zip -r ../mailer.zip .`
  (the zip is built locally and is not stored in the repository)
