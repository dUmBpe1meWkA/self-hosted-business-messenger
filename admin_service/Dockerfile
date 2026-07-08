FROM python:3.12-alpine

WORKDIR /app
RUN apk add --no-cache docker-cli docker-cli-compose
COPY installer ./installer
COPY admin_service ./admin_service

CMD ["python", "-m", "admin_service.app"]
