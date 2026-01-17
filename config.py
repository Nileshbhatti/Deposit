
# config.py
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Database Configuration
    DB_SERVER = os.getenv('DB_SERVER', 'localhost')
    DB_NAME = os.getenv('DB_NAME', 'BankOfAmerica')
    DB_USER = os.getenv('DB_USER', 'sa')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    
    # Data Generation Parameters
    NUM_CUSTOMERS = int(os.getenv('NUM_CUSTOMERS', 1000))
    MIN_ACCOUNTS_PER_CUSTOMER = int(os.getenv('MIN_ACCOUNTS_PER_CUSTOMER', 1))
    MAX_ACCOUNTS_PER_CUSTOMER = int(os.getenv('MAX_ACCOUNTS_PER_CUSTOMER', 3))
    MIN_TRANSACTIONS_PER_ACCOUNT = int(os.getenv('MIN_TRANSACTIONS_PER_ACCOUNT', 50))
    MAX_TRANSACTIONS_PER_ACCOUNT = int(os.getenv('MAX_TRANSACTIONS_PER_ACCOUNT', 200))
    
    # Date Range
    START_DATE = os.getenv('START_DATE', '2020-01-01')
    END_DATE = os.getenv('END_DATE', '2023-12-31')