# test_mail_connection.py
import os

from mail_client import MailClient
import ssl
import socket

def test_connection():
    print("=== 邮箱连接测试 ===")
    
    # 1. 基础网络测试
    print("\n1. 网络连接测试")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex(('imap.qq.com', 993))
        print(f"IMAP服务器连接: {'成功' if result == 0 else '失败'}")
        sock.close()
    except Exception as e:
        print(f"网络测试失败: {str(e)}")
    
    # 2. SSL测试
    print("\n2. SSL连接测试")
    try:
        context = ssl.create_default_context()
        with socket.create_connection(('imap.qq.com', 993)) as sock:
            with context.wrap_socket(sock, server_hostname='imap.qq.com') as ssock:
                print(f"SSL版本: {ssock.version()}")
    except Exception as e:
        print(f"SSL测试失败: {str(e)}")
    
    # 3. IMAP直接测试
    print("\n3. IMAP直接测试")
    try:
        import imaplib
        imap = imaplib.IMAP4_SSL('imap.qq.com', 993)
        imap.login(os.getenv('QQ_EMAIL'), os.getenv('QQ_AUTH_CODE'))
        print("IMAP登录成功")
        imap.logout()
    except Exception as e:
        print(f"IMAP测试失败: {str(e)}")
    
    # 4. 使用MailClient测试
    print("\n4. MailClient测试")
    client = MailClient(
        email=os.getenv('QQ_EMAIL'),
        password=os.getenv('QQ_AUTH_CODE'),
        server='imap.qq.com',
        protocol='imap',
        use_ssl=True,
        test_mode=False
    )
    
    if client.connect():
        print("MailClient连接成功")
        client.disconnect()
    else:
        print("MailClient连接失败")

if __name__ == "__main__":
    test_connection()
