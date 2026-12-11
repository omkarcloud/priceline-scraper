FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt

RUN mkdir app
WORKDIR /app
COPY . /app

EXPOSE 8000

# No browser needed: the scraper reads Priceline's own JSON calls over plain HTTP.
# On a cloud server, set PRICELINE_PROXY to a datacenter proxy (see config.py).
CMD ["python", "run.py"]
