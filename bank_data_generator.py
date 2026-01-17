import pyodbc
import pandas as pd
from faker import Faker
from datetime import datetime, timedelta
import random
import uuid
import hashlib
import secrets
from typing import List, Dict, Any
from collections import defaultdict
import time
from tqdm import tqdm
import logging
from dataclasses import dataclass

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration
@dataclass
class Config:
    DB_SERVER = 'localhost'
    DB_NAME = 'BankOfAmerica'
    DB_USER = 'sa'
    DB_PASSWORD = 'your_password'
    NUM_CUSTOMERS = 1000
    NUM_ACCOUNTS_PER_CUSTOMER = (1, 3)  # Min, Max accounts per customer
    NUM_TRANSACTIONS_PER_ACCOUNT = (50, 200)  # Min, Max transactions per account
    START_DATE = datetime(2020, 1, 1)
    END_DATE = datetime(2023, 12, 31)

config = Config()

class BankDataGenerator:
    def __init__(self):
        self.fake = Faker('en_US')
        self.conn = None
        self.cursor = None
        self.account_types = {}
        self.transaction_types = {}
        self.status_types = {}
        self.fee_schedule = {}
        
    def connect_db(self):
        """Establish database connection"""
        try:
            connection_string = f"""
                DRIVER={{ODBC Driver 17 for SQL Server}};
                SERVER={config.DB_SERVER};
                DATABASE={config.DB_NAME};
                UID={config.DB_USER};
                PWD={config.DB_PASSWORD};
                Trusted_Connection=no;
            """
            self.conn = pyodbc.connect(connection_string)
            self.cursor = self.conn.cursor()
            logger.info("Connected to database successfully")
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            raise

    def close_db(self):
        """Close database connection"""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()
        logger.info("Database connection closed")

    def load_reference_data(self):
        """Load reference tables data"""
        # Load Account Types
        self.cursor.execute("SELECT AccountTypeID, TypeCode FROM deposit.AccountType")
        self.account_types = {row.TypeCode: row.AccountTypeID for row in self.cursor.fetchall()}
        
        # Load Transaction Types
        self.cursor.execute("SELECT TransactionTypeID, TypeCode, DebitCredit FROM deposit.TransactionType")
        self.transaction_types = {}
        for row in self.cursor.fetchall():
            self.transaction_types[row.TypeCode] = {
                'id': row.TransactionTypeID,
                'debit_credit': row.DebitCredit
            }
        
        # Load Status Types
        self.cursor.execute("SELECT StatusID, StatusCode FROM deposit.TransactionStatus")
        self.status_types = {row.StatusCode: row.StatusID for row in self.cursor.fetchall()}
        
        # Load Fee Schedule
        self.cursor.execute("SELECT FeeID, FeeCode FROM deposit.FeeSchedule")
        self.fee_schedule = {row.FeeCode: row.FeeID for row in self.cursor.fetchall()}
        
        logger.info(f"Loaded {len(self.account_types)} account types, {len(self.transaction_types)} transaction types")

    def generate_customers(self, num_customers: int) -> List[Dict]:
        """Generate synthetic customer data"""
        customers = []
        logger.info(f"Generating {num_customers} customers...")
        
        for _ in tqdm(range(num_customers), desc="Creating customers"):
            customer_since = self.fake.date_between(
                start_date=config.START_DATE - timedelta(days=365*5),
                end_date=config.END_DATE - timedelta(days=365)
            )
            
            customer = {
                'SSN': self.fake.ssn().replace('-', ''),
                'FirstName': self.fake.first_name(),
                'LastName': self.fake.last_name(),
                'DateOfBirth': self.fake.date_of_birth(minimum_age=18, maximum_age=90),
                'Email': self.fake.email(),
                'PhoneNumber': self.fake.phone_number()[:20],
                'AddressLine1': self.fake.street_address(),
                'AddressLine2': self.fake.secondary_address() if random.random() > 0.7 else None,
                'City': self.fake.city(),
                'State': self.fake.state_abbr(),
                'ZipCode': self.fake.zipcode(),
                'CustomerSince': customer_since,
                'CustomerStatus': random.choice(['A', 'A', 'A', 'I', 'S']),  # Mostly active
                'CreatedDate': datetime.now(),
                'LastModifiedDate': datetime.now()
            }
            customers.append(customer)
        
        return customers

    def insert_customers(self, customers: List[Dict]) -> List[int]:
        """Insert customers and return their IDs"""
        customer_ids = []
        sql = """
        INSERT INTO deposit.Customer (
            SSN, FirstName, LastName, DateOfBirth, Email, PhoneNumber,
            AddressLine1, AddressLine2, City, State, ZipCode,
            CustomerSince, CustomerStatus, CreatedDate, LastModifiedDate
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        SELECT SCOPE_IDENTITY();
        """
        
        logger.info("Inserting customers into database...")
        for customer in tqdm(customers, desc="Inserting customers"):
            try:
                self.cursor.execute(sql, (
                    customer['SSN'], customer['FirstName'], customer['LastName'],
                    customer['DateOfBirth'], customer['Email'], customer['PhoneNumber'],
                    customer['AddressLine1'], customer['AddressLine2'], customer['City'],
                    customer['State'], customer['ZipCode'], customer['CustomerSince'],
                    customer['CustomerStatus'], customer['CreatedDate'], customer['LastModifiedDate']
                ))
                customer_id = self.cursor.fetchone()[0]
                customer_ids.append(customer_id)
            except pyodbc.IntegrityError:
                # Handle duplicate SSN (retry with new SSN)
                customer['SSN'] = self.fake.ssn().replace('-', '')
                self.cursor.execute(sql, (
                    customer['SSN'], customer['FirstName'], customer['LastName'],
                    customer['DateOfBirth'], customer['Email'], customer['PhoneNumber'],
                    customer['AddressLine1'], customer['AddressLine2'], customer['City'],
                    customer['State'], customer['ZipCode'], customer['CustomerSince'],
                    customer['CustomerStatus'], customer['CreatedDate'], customer['LastModifiedDate']
                ))
                customer_id = self.cursor.fetchone()[0]
                customer_ids.append(customer_id)
        
        self.conn.commit()
        logger.info(f"Inserted {len(customer_ids)} customers")
        return customer_ids

    def generate_accounts(self, customer_ids: List[int]) -> List[Dict]:
        """Generate accounts for customers"""
        accounts = []
        logger.info("Generating accounts...")
        
        account_counter = 100000000
        
        for customer_id in tqdm(customer_ids, desc="Creating accounts"):
            # Determine number of accounts for this customer
            num_accounts = random.randint(
                config.NUM_ACCOUNTS_PER_CUSTOMER[0],
                config.NUM_ACCOUNTS_PER_CUSTOMER[1]
            )
            
            for _ in range(num_accounts):
                account_type = random.choice(list(self.account_types.keys()))
                account_type_id = self.account_types[account_type]
                
                # Set account parameters based on type
                if account_type == 'CHK':  # Checking
                    min_balance = 25.00
                    interest_rate = random.uniform(0.01, 0.05)
                    overdraft_protection = random.choice([True, False])
                    overdraft_limit = random.uniform(100.00, 5000.00) if overdraft_protection else None
                elif account_type == 'SAV':  # Savings
                    min_balance = 100.00
                    interest_rate = random.uniform(0.05, 0.15)
                    overdraft_protection = False
                    overdraft_limit = None
                elif account_type == 'MMA':  # Money Market
                    min_balance = 2500.00
                    interest_rate = random.uniform(0.15, 0.25)
                    overdraft_protection = False
                    overdraft_limit = None
                elif account_type == 'CD':  # Certificate of Deposit
                    min_balance = 1000.00
                    interest_rate = random.uniform(0.25, 0.40)
                    overdraft_protection = False
                    overdraft_limit = None
                else:  # IRA
                    min_balance = 0.00
                    interest_rate = random.uniform(0.10, 0.20)
                    overdraft_protection = False
                    overdraft_limit = None
                
                opening_date = self.fake.date_between(
                    start_date=config.START_DATE,
                    end_date=config.END_DATE - timedelta(days=30)
                )
                
                # Determine account status
                status_options = ['A'] * 85 + ['I'] * 10 + ['C'] * 5  # Weighted probabilities
                account_status = random.choice(status_options)
                
                closing_date = None
                if account_status == 'C':
                    closing_date = self.fake.date_between(
                        start_date=opening_date + timedelta(days=30),
                        end_date=config.END_DATE
                    )
                
                # Generate account number (format: last 4 of SSN + random)
                customer_ssn = self.get_customer_ssn(customer_id)
                last_four_ssn = customer_ssn[-4:] if customer_ssn else str(random.randint(1000, 9999))
                account_number = f"{last_four_ssn}{random.randint(1000000, 9999999)}"
                
                # Initial balance
                if account_type in ['CHK', 'SAV']:
                    initial_balance = random.uniform(min_balance * 2, min_balance * 100)
                elif account_type == 'MMA':
                    initial_balance = random.uniform(2500.00, 50000.00)
                elif account_type == 'CD':
                    initial_balance = random.uniform(1000.00, 100000.00)
                else:  # IRA
                    initial_balance = random.uniform(5000.00, 250000.00)
                
                account = {
                    'AccountNumber': account_number,
                    'CustomerID': customer_id,
                    'AccountTypeID': account_type_id,
                    'AccountName': f"{self.fake.word().capitalize()} {account_type} Account",
                    'CurrentBalance': initial_balance,
                    'AvailableBalance': initial_balance,
                    'LedgerBalance': initial_balance,
                    'OpeningDate': opening_date,
                    'ClosingDate': closing_date,
                    'AccountStatus': account_status,
                    'InterestRate': round(interest_rate, 3),
                    'LastInterestDate': self.fake.date_between(
                        start_date=opening_date,
                        end_date=config.END_DATE
                    ) if random.random() > 0.3 else None,
                    'OverdraftProtection': overdraft_protection,
                    'OverdraftLimit': overdraft_limit,
                    'RoutingNumber': '051000017',
                    'CreatedDate': datetime.now(),
                    'LastModifiedDate': datetime.now()
                }
                accounts.append(account)
                account_counter += 1
        
        return accounts

    def get_customer_ssn(self, customer_id: int) -> str:
        """Retrieve customer SSN"""
        self.cursor.execute("SELECT SSN FROM deposit.Customer WHERE CustomerID = ?", customer_id)
        result = self.cursor.fetchone()
        return result[0] if result else None

    def insert_accounts(self, accounts: List[Dict]) -> List[int]:
        """Insert accounts and return their IDs"""
        account_ids = []
        sql = """
        INSERT INTO deposit.Account (
            AccountNumber, CustomerID, AccountTypeID, AccountName,
            CurrentBalance, AvailableBalance, LedgerBalance,
            OpeningDate, ClosingDate, AccountStatus, InterestRate,
            LastInterestDate, OverdraftProtection, OverdraftLimit,
            RoutingNumber, CreatedDate, LastModifiedDate
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        SELECT SCOPE_IDENTITY();
        """
        
        logger.info("Inserting accounts into database...")
        for account in tqdm(accounts, desc="Inserting accounts"):
            try:
                self.cursor.execute(sql, (
                    account['AccountNumber'], account['CustomerID'], account['AccountTypeID'],
                    account['AccountName'], account['CurrentBalance'], account['AvailableBalance'],
                    account['LedgerBalance'], account['OpeningDate'], account['ClosingDate'],
                    account['AccountStatus'], account['InterestRate'], account['LastInterestDate'],
                    account['OverdraftProtection'], account['OverdraftLimit'],
                    account['RoutingNumber'], account['CreatedDate'], account['LastModifiedDate']
                ))
                account_id = self.cursor.fetchone()[0]
                account_ids.append(account_id)
            except pyodbc.IntegrityError:
                # Handle duplicate account number
                account['AccountNumber'] = f"{account['AccountNumber'][:4]}{random.randint(1000000, 9999999)}"
                self.cursor.execute(sql, (
                    account['AccountNumber'], account['CustomerID'], account['AccountTypeID'],
                    account['AccountName'], account['CurrentBalance'], account['AvailableBalance'],
                    account['LedgerBalance'], account['OpeningDate'], account['ClosingDate'],
                    account['AccountStatus'], account['InterestRate'], account['LastInterestDate'],
                    account['OverdraftProtection'], account['OverdraftLimit'],
                    account['RoutingNumber'], account['CreatedDate'], account['LastModifiedDate']
                ))
                account_id = self.cursor.fetchone()[0]
                account_ids.append(account_id)
        
        self.conn.commit()
        logger.info(f"Inserted {len(account_ids)} accounts")
        return account_ids

    def generate_account_holders(self, accounts: List[Dict], customer_ids: List[int]) -> List[Dict]:
        """Generate joint account holders"""
        account_holders = []
        logger.info("Generating joint account holders...")
        
        # Create a mapping of account_id to customer_id from accounts
        primary_holders = {account['AccountNumber']: account['CustomerID'] for account in accounts}
        
        # For some accounts, add secondary holders
        for account in tqdm(accounts, desc="Creating joint accounts"):
            # 20% of accounts have joint holders
            if random.random() < 0.2:
                # Select a random customer (different from primary)
                potential_secondaries = [cid for cid in customer_ids if cid != account['CustomerID']]
                if potential_secondaries:
                    secondary_customer_id = random.choice(potential_secondaries)
                    
                    account_holder = {
                        'AccountID': None,  # Will be filled after insert
                        'CustomerID': secondary_customer_id,
                        'HolderType': 'S',  # Secondary
                        'OwnershipPercentage': random.choice([25.00, 33.33, 50.00]),
                        'AddedDate': account['OpeningDate'] + timedelta(days=random.randint(1, 365)),
                        'RemovedDate': None
                    }
                    account_holders.append((account['AccountNumber'], account_holder))
        
        return account_holders

    def insert_account_holders(self, account_holders_data, account_mapping):
        """Insert account holders"""
        sql = """
        INSERT INTO deposit.AccountHolder (
            AccountID, CustomerID, HolderType, OwnershipPercentage,
            AddedDate, RemovedDate
        ) VALUES (?, ?, ?, ?, ?, ?)
        """
        
        logger.info("Inserting account holders...")
        count = 0
        for account_number, holder_data in tqdm(account_holders_data, desc="Inserting account holders"):
            account_id = account_mapping.get(account_number)
            if account_id:
                try:
                    self.cursor.execute(sql, (
                        account_id,
                        holder_data['CustomerID'],
                        holder_data['HolderType'],
                        holder_data['OwnershipPercentage'],
                        holder_data['AddedDate'],
                        holder_data['RemovedDate']
                    ))
                    count += 1
                except pyodbc.IntegrityError:
                    continue
        
        self.conn.commit()
        logger.info(f"Inserted {count} joint account holders")

    def generate_transactions(self, accounts: List[Dict]) -> List[Dict]:
        """Generate transactions for accounts"""
        transactions = []
        logger.info("Generating transactions...")
        
        for account in tqdm(accounts, desc="Creating transactions"):
            account_id = None  # Will be retrieved later
            opening_date = account['OpeningDate']
            closing_date = account['ClosingDate'] or config.END_DATE
            
            # Determine number of transactions
            num_transactions = random.randint(
                config.NUM_TRANSACTIONS_PER_ACCOUNT[0],
                config.NUM_TRANSACTIONS_PER_ACCOUNT[1]
            )
            
            # Create transaction dates
            transaction_dates = sorted([
                self.fake.date_time_between(
                    start_date=opening_date,
                    end_date=closing_date
                )
                for _ in range(num_transactions)
            ])
            
            running_balance = account['CurrentBalance']
            
            for i, trans_date in enumerate(transaction_dates):
                # Determine transaction type
                trans_type_weights = {
                    'DEP': 20, 'WDL': 15, 'CHK': 10, 'TFR': 5,
                    'FEE': 5, 'INT': 5, 'ATM': 20, 'POS': 15,
                    'ACH': 3, 'WIR': 2
                }
                trans_type = random.choices(
                    list(trans_type_weights.keys()),
                    weights=list(trans_type_weights.values())
                )[0]
                
                trans_type_info = self.transaction_types[trans_type]
                
                # Determine amount based on transaction type
                if trans_type == 'DEP':
                    amount = random.uniform(100.00, 10000.00)
                elif trans_type == 'WDL':
                    amount = random.uniform(20.00, 500.00)
                elif trans_type == 'CHK':
                    amount = random.uniform(50.00, 5000.00)
                elif trans_type == 'ATM':
                    amount = random.uniform(20.00, 500.00)
                elif trans_type == 'POS':
                    amount = random.uniform(10.00, 1000.00)
                elif trans_type == 'INT':
                    amount = random.uniform(1.00, 500.00)
                elif trans_type == 'FEE':
                    amount = random.uniform(5.00, 35.00)
                else:  # Transfers
                    amount = random.uniform(100.00, 5000.00)
                
                # Determine debit/credit
                if trans_type_info['debit_credit'] == 'D':
                    amount = -abs(amount)
                elif trans_type_info['debit_credit'] == 'C':
                    amount = abs(amount)
                else:  # 'B' for both - need to determine
                    amount = random.choice([abs(amount), -abs(amount)])
                
                # Update running balance
                running_balance += amount
                
                # Determine status
                if random.random() < 0.95:  # 95% completed
                    status_id = self.status_types['COMP']
                    posting_date = trans_date + timedelta(hours=random.randint(1, 24))
                else:
                    status_id = random.choice([
                        self.status_types['PEND'],
                        self.status_types['FAIL'],
                        self.status_types['HOLD']
                    ])
                    posting_date = None
                
                # Generate description based on type
                descriptions = {
                    'DEP': ['Cash Deposit', 'Check Deposit', 'Mobile Deposit', 'Direct Deposit'],
                    'WDL': ['Cash Withdrawal', 'Counter Withdrawal'],
                    'ATM': ['ATM Withdrawal', 'ATM Deposit'],
                    'POS': ['Grocery Store', 'Gas Station', 'Restaurant', 'Online Purchase'],
                    'FEE': ['Monthly Fee', 'Overdraft Fee', 'ATM Fee', 'Wire Fee'],
                    'INT': ['Interest Payment', 'Dividend'],
                    'ACH': ['ACH Payment', 'ACH Deposit', 'Auto Payment'],
                    'WIR': ['Wire Transfer Out', 'Wire Transfer In']
                }
                
                description = random.choice(descriptions.get(trans_type, ['Transaction']))
                
                # Generate merchant for POS
                merchant_name = None
                if trans_type == 'POS':
                    merchant_name = self.fake.company()
                
                # Generate check number for check transactions
                check_number = None
                if trans_type == 'CHK':
                    check_number = str(random.randint(1000, 9999))
                
                # Determine channel
                channel_weights = {
                    'ONLINE': 40, 'MOBILE': 30, 'BRANCH': 15,
                    'ATM': 10, 'PHONE': 3, 'POS': 2
                }
                channel = random.choices(
                    list(channel_weights.keys()),
                    weights=list(channel_weights.values())
                )[0]
                
                transaction = {
                    'TransactionReference': str(uuid.uuid4()),
                    'AccountNumber': account['AccountNumber'],  # For mapping later
                    'TransactionTypeID': trans_type_info['id'],
                    'StatusID': status_id,
                    'TransactionDate': trans_date,
                    'PostingDate': posting_date,
                    'Amount': round(amount, 2),
                    'RunningBalance': round(running_balance, 2),
                    'Description': description,
                    'MerchantName': merchant_name,
                    'CheckNumber': check_number,
                    'Location': f"{self.fake.city()}, {self.fake.state_abbr()}",
                    'Channel': channel,
                    'CreatedDate': datetime.now()
                }
                transactions.append(transaction)
        
        return transactions

    def insert_transactions(self, transactions: List[Dict], account_mapping: Dict) -> List[int]:
        """Insert transactions and return their IDs"""
        transaction_ids = []
        sql = """
        INSERT INTO deposit.[Transaction] (
            TransactionReference, AccountID, TransactionTypeID, StatusID,
            TransactionDate, PostingDate, Amount, RunningBalance,
            Description, MerchantName, CheckNumber, Location, Channel, CreatedDate
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        SELECT SCOPE_IDENTITY();
        """
        
        logger.info("Inserting transactions into database...")
        for trans in tqdm(transactions, desc="Inserting transactions"):
            account_id = account_mapping.get(trans['AccountNumber'])
            if account_id:
                try:
                    self.cursor.execute(sql, (
                        trans['TransactionReference'],
                        account_id,
                        trans['TransactionTypeID'],
                        trans['StatusID'],
                        trans['TransactionDate'],
                        trans['PostingDate'],
                        trans['Amount'],
                        trans['RunningBalance'],
                        trans['Description'],
                        trans['MerchantName'],
                        trans['CheckNumber'],
                        trans['Location'],
                        trans['Channel'],
                        trans['CreatedDate']
                    ))
                    transaction_id = self.cursor.fetchone()[0]
                    transaction_ids.append(transaction_id)
                except Exception as e:
                    logger.warning(f"Failed to insert transaction: {e}")
                    continue
        
        self.conn.commit()
        logger.info(f"Inserted {len(transaction_ids)} transactions")
        return transaction_ids

    def generate_transfers(self, transaction_ids: List[int], transactions: List[Dict]) -> List[Dict]:
        """Generate transfer records"""
        transfers = []
        logger.info("Generating transfers...")
        
        # Find transfer transactions
        transfer_transactions = []
        for idx, trans in enumerate(transactions):
            if self.get_transaction_type_code(trans['TransactionTypeID']) == 'TFR':
                transfer_transactions.append((idx, trans))
        
        # Pair transfer transactions (from/to)
        for i in range(0, len(transfer_transactions) - 1, 2):
            if i + 1 < len(transfer_transactions):
                idx_from, trans_from = transfer_transactions[i]
                idx_to, trans_to = transfer_transactions[i + 1]
                
                # Ensure one is negative (outgoing) and one is positive (incoming)
                if trans_from['Amount'] * trans_to['Amount'] < 0:
                    # Negative amount is from, positive is to
                    if trans_from['Amount'] < 0:
                        from_trans_id = transaction_ids[idx_from]
                        to_trans_id = transaction_ids[idx_to]
                        amount = abs(trans_from['Amount'])
                    else:
                        from_trans_id = transaction_ids[idx_to]
                        to_trans_id = transaction_ids[idx_from]
                        amount = abs(trans_to['Amount'])
                    
                    transfer = {
                        'TransactionFromID': from_trans_id,
                        'TransactionToID': to_trans_id,
                        'TransferDate': trans_from['TransactionDate'],
                        'TransferAmount': round(amount, 2),
                        'TransferReference': f"TRF{random.randint(10000000, 99999999)}"
                    }
                    transfers.append(transfer)
        
        return transfers

    def get_transaction_type_code(self, type_id: int) -> str:
        """Get transaction type code from ID"""
        for code, info in self.transaction_types.items():
            if info['id'] == type_id:
                return code
        return None

    def insert_transfers(self, transfers: List[Dict]):
        """Insert transfers"""
        if not transfers:
            return
        
        sql = """
        INSERT INTO deposit.AccountTransfer (
            TransactionFromID, TransactionToID, TransferDate,
            TransferAmount, TransferReference
        ) VALUES (?, ?, ?, ?, ?)
        """
        
        logger.info("Inserting transfers...")
        for transfer in tqdm(transfers, desc="Inserting transfers"):
            try:
                self.cursor.execute(sql, (
                    transfer['TransactionFromID'],
                    transfer['TransactionToID'],
                    transfer['TransferDate'],
                    transfer['TransferAmount'],
                    transfer['TransferReference']
                ))
            except Exception as e:
                logger.warning(f"Failed to insert transfer: {e}")
                continue
        
        self.conn.commit()
        logger.info(f"Inserted {len(transfers)} transfers")

    def generate_debit_cards(self, accounts: List[Dict]) -> List[Dict]:
        """Generate debit cards for checking accounts"""
        debit_cards = []
        logger.info("Generating debit cards...")
        
        for account in tqdm(accounts, desc="Creating debit cards"):
            # Only checking accounts get debit cards (70% of them)
            if account['AccountTypeID'] == self.account_types['CHK'] and random.random() < 0.7:
                num_cards = random.randint(1, 2)  # 1-2 cards per account
                
                for _ in range(num_cards):
                    # Generate card number (simplified)
                    card_number = f"4{random.randint(100, 999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}"
                    
                    # Mask for display
                    masked_number = f"**** **** **** {card_number[-4:]}"
                    
                    card = {
                        'AccountNumber': account['AccountNumber'],
                        'CardNumber': card_number,
                        'MaskedNumber': masked_number,
                        'CardHolderName': f"{self.fake.first_name()} {self.fake.last_name()}",
                        'ExpirationDate': self.fake.date_between(
                            start_date='+1y',
                            end_date='+5y'
                        ),
                        'CVV': str(random.randint(100, 9999)).zfill(4),
                        'IssueDate': account['OpeningDate'] + timedelta(days=random.randint(1, 30)),
                        'ActivationDate': None,
                        'CardStatus': random.choice(['I', 'A', 'A', 'A']),  # Mostly active
                        'DailyLimit': random.choice([500.00, 1000.00, 2000.00, 5000.00]),
                        'TransactionLimit': random.choice([100.00, 250.00, 500.00, 1000.00]),
                        'LastUsedDate': self.fake.date_between(
                            start_date=account['OpeningDate'],
                            end_date=config.END_DATE
                        ) if random.random() > 0.3 else None
                    }
                    debit_cards.append(card)
        
        return debit_cards

    def insert_debit_cards(self, debit_cards: List[Dict], account_mapping: Dict):
        """Insert debit cards"""
        sql = """
        INSERT INTO deposit.DebitCard (
            AccountID, CardNumber, CardHolderName, ExpirationDate,
            CVV, IssueDate, ActivationDate, CardStatus,
            DailyLimit, TransactionLimit, LastUsedDate
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        logger.info("Inserting debit cards...")
        count = 0
        for card in tqdm(debit_cards, desc="Inserting debit cards"):
            account_id = account_mapping.get(card['AccountNumber'])
            if account_id:
                try:
                    activation_date = card['ActivationDate']
                    if activation_date is None and card['CardStatus'] == 'A':
                        activation_date = card['IssueDate'] + timedelta(days=random.randint(1, 7))
                    
                    self.cursor.execute(sql, (
                        account_id,
                        card['CardNumber'],
                        card['CardHolderName'],
                        card['ExpirationDate'],
                        card['CVV'],
                        card['IssueDate'],
                        activation_date,
                        card['CardStatus'],
                        card['DailyLimit'],
                        card['TransactionLimit'],
                        card['LastUsedDate']
                    ))
                    count += 1
                except pyodbc.IntegrityError:
                    # Duplicate card number
                    continue
        
        self.conn.commit()
        logger.info(f"Inserted {count} debit cards")

    def generate_statements(self, accounts: List[Dict], account_mapping: Dict):
        """Generate monthly statements for accounts"""
        logger.info("Generating account statements...")
        
        sql = """
        INSERT INTO deposit.AccountStatement (
            AccountID, StatementDate, StartDate, EndDate,
            BeginningBalance, EndingBalance, TotalCredits,
            TotalDebits, InterestEarned, FeesCharged,
            StatementGeneratedDate
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        count = 0
        for account in tqdm(accounts, desc="Generating statements"):
            account_id = account_mapping.get(account['AccountNumber'])
            if not account_id:
                continue
            
            opening_date = account['OpeningDate']
            closing_date = account['ClosingDate'] or config.END_DATE
            
            # Generate monthly statements
            current_date = opening_date.replace(day=1)
            while current_date < closing_date:
                # Statement period (monthly)
                start_date = current_date
                end_date = (current_date + timedelta(days=32)).replace(day=1) - timedelta(days=1)
                if end_date > closing_date:
                    end_date = closing_date
                
                # Generate statement data
                statement_date = end_date + timedelta(days=1)
                
                # Get transactions for this period
                self.cursor.execute("""
                    SELECT Amount, TransactionTypeID
                    FROM deposit.[Transaction] 
                    WHERE AccountID = ? 
                    AND PostingDate BETWEEN ? AND ?
                    AND StatusID = ?
                """, (account_id, start_date, end_date, self.status_types['COMP']))
                
                transactions = self.cursor.fetchall()
                
                if transactions:
                    total_credits = sum(t[0] for t in transactions if t[0] > 0)
                    total_debits = abs(sum(t[0] for t in transactions if t[0] < 0))
                    
                    # Get beginning balance (from previous statement or opening balance)
                    self.cursor.execute("""
                        SELECT EndingBalance 
                        FROM deposit.AccountStatement 
                        WHERE AccountID = ? AND EndDate < ?
                        ORDER BY EndDate DESC
                    """, (account_id, start_date))
                    
                    prev_balance = self.cursor.fetchone()
                    beginning_balance = prev_balance[0] if prev_balance else account['CurrentBalance']
                    
                    ending_balance = beginning_balance + total_credits - total_debits
                    
                    # Calculate interest and fees
                    interest_earned = random.uniform(0.00, total_credits * 0.01) if total_credits > 0 else 0.00
                    fees_charged = random.uniform(0.00, total_debits * 0.02) if total_debits > 0 else 0.00
                    
                    try:
                        self.cursor.execute(sql, (
                            account_id,
                            statement_date,
                            start_date,
                            end_date,
                            round(beginning_balance, 2),
                            round(ending_balance, 2),
                            round(total_credits, 2),
                            round(total_debits, 2),
                            round(interest_earned, 2),
                            round(fees_charged, 2),
                            statement_date
                        ))
                        count += 1
                    except Exception:
                        pass
                
                # Move to next month
                current_date = (current_date + timedelta(days=32)).replace(day=1)
        
        self.conn.commit()
        logger.info(f"Generated {count} account statements")

    def update_account_balances(self, account_mapping: Dict):
        """Update account balances based on latest transactions"""
        logger.info("Updating account balances...")
        
        sql = """
        UPDATE a
        SET a.CurrentBalance = t.RunningBalance,
            a.AvailableBalance = t.RunningBalance,
            a.LedgerBalance = t.RunningBalance,
            a.LastModifiedDate = GETDATE()
        FROM deposit.Account a
        INNER JOIN (
            SELECT AccountID, MAX(TransactionDate) as LatestDate
            FROM deposit.[Transaction]
            GROUP BY AccountID
        ) latest ON a.AccountID = latest.AccountID
        INNER JOIN deposit.[Transaction] t 
            ON a.AccountID = t.AccountID 
            AND t.TransactionDate = latest.LatestDate
        WHERE a.AccountID = ?
        """
        
        for account_id in tqdm(account_mapping.values(), desc="Updating balances"):
            try:
                self.cursor.execute(sql, account_id)
            except Exception:
                continue
        
        self.conn.commit()
        logger.info("Account balances updated")

    def generate_all_data(self):
        """Main method to generate all data"""
        try:
            self.connect_db()
            self.load_reference_data()
            
            # Step 1: Generate and insert customers
            customers = self.generate_customers(config.NUM_CUSTOMERS)
            customer_ids = self.insert_customers(customers)
            
            # Step 2: Generate and insert accounts
            accounts = self.generate_accounts(customer_ids)
            account_ids = self.insert_accounts(accounts)
            
            # Create account number to ID mapping
            account_mapping = {acc['AccountNumber']: acc_id 
                             for acc, acc_id in zip(accounts, account_ids)}
            
            # Step 3: Generate and insert joint account holders
            account_holders = self.generate_account_holders(accounts, customer_ids)
            self.insert_account_holders(account_holders, account_mapping)
            
            # Step 4: Generate and insert transactions
            transactions = self.generate_transactions(accounts)
            transaction_ids = self.insert_transactions(transactions, account_mapping)
            
            # Step 5: Generate and insert transfers
            transfers = self.generate_transfers(transaction_ids, transactions)
            self.insert_transfers(transfers)
            
            # Step 6: Generate and insert debit cards
            debit_cards = self.generate_debit_cards(accounts)
            self.insert_debit_cards(debit_cards, account_mapping)
            
            # Step 7: Generate statements
            self.generate_statements(accounts, account_mapping)
            
            # Step 8: Update account balances
            self.update_account_balances(account_mapping)
            
            logger.info("Data generation completed successfully!")
            
            # Print summary
            self.print_summary()
            
        except Exception as e:
            logger.error(f"Error during data generation: {e}")
            raise
        finally:
            self.close_db()

    def print_summary(self):
        """Print summary of generated data"""
        summary_queries = {
            'Customers': 'SELECT COUNT(*) FROM deposit.Customer',
            'Accounts': 'SELECT COUNT(*) FROM deposit.Account',
            'Transactions': 'SELECT COUNT(*) FROM deposit.[Transaction]',
            'Debit Cards': 'SELECT COUNT(*) FROM deposit.DebitCard',
            'Account Holders': 'SELECT COUNT(*) FROM deposit.AccountHolder',
            'Transfers': 'SELECT COUNT(*) FROM deposit.AccountTransfer',
            'Statements': 'SELECT COUNT(*) FROM deposit.AccountStatement'
        }
        
        logger.info("\n" + "="*50)
        logger.info("DATA GENERATION SUMMARY")
        logger.info("="*50)
        
        for label, query in summary_queries.items():
            try:
                self.cursor.execute(query)
                count = self.cursor.fetchone()[0]
                logger.info(f"{label}: {count:,}")
            except Exception:
                logger.info(f"{label}: N/A")
        
        # Get balance statistics
        self.cursor.execute("""
            SELECT 
                AVG(CurrentBalance) as AvgBalance,
                SUM(CurrentBalance) as TotalBalance,
                MIN(CurrentBalance) as MinBalance,
                MAX(CurrentBalance) as MaxBalance
            FROM deposit.Account
            WHERE AccountStatus = 'A'
        """)
        
        stats = self.cursor.fetchone()
        logger.info("\nAccount Balance Statistics:")
        logger.info(f"  Average Balance: ${stats.AvgBalance:,.2f}")
        logger.info(f"  Total Balance: ${stats.TotalBalance:,.2f}")
        logger.info(f"  Minimum Balance: ${stats.MinBalance:,.2f}")
        logger.info(f"  Maximum Balance: ${stats.MaxBalance:,.2f}")
        
        logger.info("="*50)

def main():
    """Main execution function"""
    logger.info("Starting Bank of America synthetic data generation...")
    
    start_time = time.time()
    
    try:
        generator = BankDataGenerator()
        generator.generate_all_data()
        
        elapsed_time = time.time() - start_time
        logger.info(f"Total execution time: {elapsed_time:.2f} seconds")
        
    except KeyboardInterrupt:
        logger.info("Data generation interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    # Install required packages: pip install pyodbc faker pandas tqdm
    main()