FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/desk/src
WORKDIR /desk
COPY src src
COPY tests tests
COPY examples examples
EXPOSE 23641
CMD ["python", "-m", "foilpulse", "--ledger", "/state/witness.sqlite", "serve", "--host", "0.0.0.0", "--port", "23641"]
