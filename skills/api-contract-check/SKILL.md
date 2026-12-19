---
name: api-contract-check
description: Check what breaks across CampusEats services. Use before adding, changing or removing a route, response field, error code or RabbitMQ event, or when one service calls another, as in CE-4.
---

Run this check before writing any code. The goal is to find what would break
in the other services.

1. Describe the contract in a few lines: the service that owns it, the method
   and path (or the event name), the request fields, the response fields with
   their types, the status codes and the error codes. For a change, show the
   version before and after.
2. List every service that could depend on it: the gateway, every service that
   calls the route over REST, and every consumer of the event. Use the
   architecture in CLAUDE.md as the starting point.
3. Read the real code of the owner and of each of those services through the
   GitHub connector. If it is not available, ask the user to attach the files
   (app/routes.py, app/models.py, the HTTP client code, the event code, and
   services/gateway/app/main.py) and wait. Never guess what a file contains.
4. Compare both sides and check:
   - path, method, and whether the gateway treats the route as public
   - field names, types, and required or optional fields
   - money is an integer number of centimes
   - errors follow {"error": {"code", "message"}} and use the expected codes
   - what the caller does if the other service is down, slow or returns 404
   - the call uses the service URL from the environment, not the gateway
   - no service reads another service's database or imports its code
   - the event payload is the same for the publisher and the consumer
5. Report the result in a table with these columns: Service, File, What it
   expects, What would break, Severity (breaking, risky or safe), Fix.
   If nothing depends on the contract yet, say so clearly.
6. Finish with one verdict: SAFE, SAFE WITH CHANGES or BREAKING. For a breaking
   change, propose a compatible option first, such as adding a new field and
   keeping the old one.
7. Draft a short comment for the Jira ticket with the contract, the findings
   and the verdict. Post it only after the user approves it.
8. STOP. Do not write or change code until the user approves the result.
