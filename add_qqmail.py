# add_qqmail.py
import os

from pymongo import MongoClient
from flask_bcrypt import Bcrypt

def add_qq_account():
    client = MongoClient('mongodb://localhost:27017/')
    db = client.mail_filter
    
    bcrypt = Bcrypt()
    db.users.update_one(
        {'email': os.getenv('QQ_EMAIL')},  # 替换为您的QQ邮箱
        {'$set': {
            'password': bcrypt.generate_password_hash(os.getenv('QQ_AUTH_CODE')).decode('utf-8')
        }},
        upsert=True
    )
    print("QQ邮箱账号已添加")

if __name__ == "__main__":
    add_qq_account()
