import os
import requests

PROJECT_TOKEN = "proj_shkwqY3hE8bVtP19BR8PM8N7YWS9t3lp"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Fetch configs from ConfigHub
response = requests.get(
    "http://127.0.0.1:8000/api/v1/config/",
    headers={"X-Project-Token": PROJECT_TOKEN}
)
configs = response.json().get("configs", {})

# Use directly — all values managed from the ConfigHub website
TEMPLATE_EXCEL  = os.path.join(BASE_DIR, configs["TEMPLATE_EXCEL"])
OUTPUT_EXCEL    = os.path.join(BASE_DIR, configs["OUTPUT_FILENAME"])
EXCEL_HEADER_ROW = int(configs["EXCEL_HEADER_ROW"])
XML_EXTENSION   = configs["XML_EXTENSION"]
PDF_EXTENSION   = configs["PDF_EXTENSION"]

DB_CONFIG = {
    "host":     configs["DB_HOST"],
    "port":     configs["DB_PORT"],
    "dbname":   configs["DB_NAME"],
    "user":     configs["DB_USER"],
    "password": configs["DB_PASSWORD"],
}
