# batch_generator.py
import psutil
import math

class BatchBankDataGenerator(BankDataGenerator):
    def __init__(self, batch_size=10000):
        super().__init__()
        self.batch_size = batch_size
    
    def insert_customers_batch(self, customers):
        """Insert customers in batches"""
        sql = """
        INSERT INTO deposit.Customer (...) VALUES (...)
        """
        
        for i in range(0, len(customers), self.batch_size):
            batch = customers[i:i + self.batch_size]
            # Use executemany for batch insert
            self.cursor.executemany(sql, batch)
            self.conn.commit()
            logger.info(f"Inserted batch {i//self.batch_size + 1}")
    
    def check_memory_usage(self):
        """Check memory usage before large operations"""
        memory = psutil.virtual_memory()
        if memory.percent > 85:
            logger.warning("High memory usage detected")
            return False
        return True