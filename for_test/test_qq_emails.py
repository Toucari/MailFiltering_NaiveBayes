import unittest
from mail_identification import emailCheck

class TestQQEmailProcessing(unittest.TestCase):
    def test_qqmail_header(self):
        # 模拟包含QQ邮箱特征的邮件
        qq_mail = '''
Received: from qq.com (unknown [119.147.6.228])
X-QQ-mid: xmscales7t2154872093t0qs3k3
Date: Wed, 15 May 2024 10:00:00 +0800
Content-Type: multipart/alternative;

尊敬的客户，您的订单已发货。物流单号：SF123456789。请关注物流信息'''
        
        # 预期正常邮件应返回0
        self.assertEqual(emailCheck(qq_mail), 0)

    def test_spam_with_threshold(self):
        # 边界测试：模型置信度0.79的样本
        spam_mail = '点击领取万元现金红包 http://malicious.xx/register'
        
        # 调整阈值后应判定为正常邮件（0）
        self.assertEqual(emailCheck(spam_mail), 0)

if __name__ == '__main__':
    unittest.main()