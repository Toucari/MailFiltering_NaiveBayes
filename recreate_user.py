# recreate_user.py
import os

from pymongo import MongoClient
from flask_bcrypt import Bcrypt

def recreate_user():
    client = MongoClient('mongodb://localhost:27017/')
    db = client.mail_filter
    
    # 删除旧记录
    db.users.delete_one({'email': os.getenv('QQ_EMAIL')})
    
    # 创建新记录
    bcrypt = Bcrypt()
    hashed_password = bcrypt.generate_password_hash(os.getenv('QQ_AUTH_CODE')).decode('utf-8')
    
    result = db.users.insert_one({
        'email': os.getenv('QQ_EMAIL'),
        'password': hashed_password
    })
    
    # 验证
    user = db.users.find_one({'_id': result.inserted_id})
    print("新用户记录:", user)
    print("密码验证测试:", bcrypt.check_password_hash(user['password'], os.getenv('QQ_AUTH_CODE')))

if __name__ == "__main__":
    recreate_user()
