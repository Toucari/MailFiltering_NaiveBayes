
import imaplib
import poplib
import email
import ssl
import socket
from email.header import decode_header
from pymongo import MongoClient
import mail_identification as mi
from datetime import datetime
import os
import re
import uuid
import logging
import random

class MailClient:
    def __init__(self, email, password, protocol='imap', server='imap.gmail.com',
                 port=None, use_ssl=True, test_mode=False):
        """
        邮件客户端初始化
        :param email: 邮箱地址
        :param password: 邮箱密码/授权码
        :param protocol: 协议类型 'imap' 或 'pop3'
        :param server: 邮件服务器地址
        :param port: 自定义端口号
        :param use_ssl: 是否使用SSL加密
        :param test_mode: 测试模式，使用模拟数据
        """
        self.email = email
        self.password = password
        self.protocol = protocol.lower()
        self.server = server
        self.use_ssl = use_ssl
        self.port = port or (993 if use_ssl and protocol == 'imap' else 
                            995 if use_ssl else 
                            143 if protocol == 'imap' else 110)
        self.client = None
        self.test_mode = test_mode
        self.db = MongoClient('mongodb://localhost:27017/').mail_filter
        
        if test_mode:
            print('[测试模式] 将使用模拟数据，不会连接真实邮件服务器')

    def fetch_emails(self, limit=50, mark_as_read=False, get_all=False):
        """
        获取邮件列表
        :param limit: 单次最大获取数量(当get_all=False时生效)
        :param mark_as_read: 是否标记为已读
        :param get_all: 是否获取全部邮件(忽略limit参数)
        :return: 邮件列表
        :raises: RuntimeError 如果测试模式下无法生成邮件或连接失败
        """
        if self.test_mode:
            print(f'[测试模式] 生成 {limit} 封模拟邮件')
            emails = self._get_test_emails(limit)
            if not emails or len(emails) == 0:
                raise RuntimeError('测试模式未能生成模拟邮件')
            return emails
        
        if not self.client:
            raise RuntimeError('未连接到邮件服务器')
            
        try:
            emails = []
            if self.protocol == 'imap':
                # 搜索所有邮件
                _, message_numbers = self.client.search(None, 'ALL')
                message_numbers = message_numbers[0].split()
                
                # 从最新的邮件开始获取
                for num in reversed(message_numbers[:limit]):
                    _, msg_data = self.client.fetch(num, '(RFC822)')
                    email_body = msg_data[0][1]
                    
                    # 解析邮件
                    email_data = self._parse_email(email_body)
                    
                    # 使用邮件识别模块判断是否为垃圾邮件
                    is_spam = mi.emailCheck(email_data['body'])
                    email_data['is_spam'] = bool(is_spam)
                    
                    # 如果需要标记为已读
                    if mark_as_read:
                        self.client.store(num, '+FLAGS', '\\Seen')
                    
                    # 存储到MongoDB
                    email_data['user'] = self.email
                    self.db.mails.update_one(
                        {'user': self.email, 'subject': email_data['subject'], 'date': email_data['date']},
                        {'$set': email_data},
                        upsert=True
                    )
                    
                    emails.append(email_data)
                    
            elif self.protocol == 'pop3':
                # 获取邮件数量
                num_messages = len(self.client.list()[1])
                start_idx = 1 if get_all else max(1, num_messages - limit + 1)
                for i in range(start_idx, num_messages + 1):
                    # 获取邮件
                    lines = self.client.retr(i)[1]
                    email_body = b'\n'.join(lines)
                    
                    # 解析邮件
                    email_data = self._parse_email(email_body)
                    
                    # 判断是否为垃圾邮件
                    is_spam = mi.emailCheck(email_data['body'])
                    email_data['is_spam'] = bool(is_spam)
                    
                    # 存储到MongoDB
                    email_data['user'] = self.email
                    self.db.mails.update_one(
                        {'user': self.email, 'subject': email_data['subject'], 'date': email_data['date']},
                        {'$set': email_data},
                        upsert=True
                    )
                    
                    emails.append(email_data)
            
            return emails
            
        except Exception as e:
            print(f"获取邮件失败: {str(e)}")
            raise RuntimeError(f"获取邮件失败: {str(e)}")

    def _get_test_emails(self, limit):
        """生成测试用模拟邮件"""
        test_emails = [
            # 正常邮件模板
            {
                'subject': "重要通知：系统升级维护",
                'content': "尊敬的客户，系统将于今晚12点进行升级维护，预计耗时2小时。",
                'is_spam': False
            },
            {
                'subject': "您的订单 #{} 已发货".format(random.randint(10000,99999)),
                'content': "您的订单已通过{}快递发货，预计{}天内送达。".format(
                    random.choice(['顺丰','中通','圆通']),
                    random.randint(1,5)
                ),
                'is_spam': False
            },
            {
                'subject': "会议邀请：{}".format(random.choice(['项目评审','产品讨论','需求确认'])),
                'content': "邀请您参加{}的{}会议，时间{}，会议室{}。".format(
                    random.choice(['明天','下周']),
                    random.choice(['项目评审','产品讨论']),
                    random.choice(['上午10点','下午2点','下午4点']),
                    random.choice(['A','B','C'])
                ),
                'is_spam': False
            },
            # 垃圾邮件模板
            {
                'subject': "{}：{}".format(
                    random.choice(['限时优惠','特价促销','惊喜大礼']),
                    random.choice(['免费领取iPhone','全场5折起','买一送一'])
                ),
                'content': "点击链接立即{}！{}".format(
                    random.choice(['领取','抢购','参与']),
                    random.choice(['限时优惠','错过不再','最后机会'])
                ),
                'is_spam': True
            },
            {
                'subject': "恭喜您获得{}奖励".format(random.choice(['百万大奖','神秘礼品','现金红包'])),
                'content': "您已被随机抽中为幸运用户，请立即点击领取您的{}！".format(
                    random.choice(['百万大奖','神秘礼品','现金红包'])
                ),
                'is_spam': True
            }
        ]
        
        emails = []
        used_templates = []
        for i in range(1, limit+1):
            # 确保不重复使用相同模板
            available_templates = [t for t in test_emails if t not in used_templates]
            if not available_templates:
                available_templates = test_emails.copy()
                used_templates = []
                
            email_template = random.choice(available_templates)
            used_templates.append(email_template)
            
            emails.append({
                'subject': f"测试邮件 {i}: {email_template['subject']}",
                'from': 'test.sender@example.com',
                'date': datetime.now(),
                'content': email_template['content'],
                'summary': email_template['content'][:50] + "...",
                'is_spam': email_template['is_spam']
            })
        return emails

    # 其他原有方法保持不变...
    def connect(self, timeout=10):
        """
        连接邮件服务器
        :param timeout: 连接超时时间(秒)
        :return: (成功状态, 错误信息)
        """
        if self.test_mode:
            print("[测试模式] 跳过实际连接")
            return True, None
            
        print(f"\n=== 邮箱连接详情 ===")
        print(f"服务器: {self.server}")
        print(f"端口: {self.port}")
        print(f"协议: {self.protocol}")
        print(f"SSL: {self.use_ssl}")
        print(f"超时: {timeout}秒")
        
        try:
            # 验证协议类型
            if self.protocol not in ["imap", "pop3"]:
                return False, "不支持的协议类型，请使用IMAP或POP3"
            
            # 设置超时
            socket.setdefaulttimeout(timeout)
            
            try:
                if self.protocol == 'imap':
                    print("尝试IMAP连接...")
                    if self.use_ssl:
                        self.client = imaplib.IMAP4_SSL(
                            self.server, 
                            self.port,
                            ssl_context=ssl.create_default_context()
                        )
                    else:
                        self.client = imaplib.IMAP4(self.server, self.port)
                        
                    print("IMAP连接成功，尝试登录...")
                    self.client.login(self.email, self.password)
                    print("登录成功，选择收件箱...")
                    self.client.select('INBOX')
                    print("收件箱选择成功")
                    return True, None
                    
                elif self.protocol == 'pop3':
                    print("尝试POP3连接...")
                    if self.use_ssl:
                        self.client = poplib.POP3_SSL(self.server, self.port)
                    else:
                        self.client = poplib.POP3(self.server, self.port)
                    
                    print("POP3连接成功，尝试登录...")
                    self.client.user(self.email)
                    self.client.pass_(self.password)
                    print("登录成功")
                    return True, None
                    
            except socket.timeout:
                return False, "连接超时，请检查网络或服务器地址"
            except socket.gaierror:
                return False, "无法解析服务器地址，请检查服务器配置"
            except imaplib.IMAP4.error as e:
                if "AUTHENTICATIONFAILED" in str(e):
                    return False, "认证失败，请检查邮箱和授权码"
                return False, f"IMAP错误: {str(e)}"
            except poplib.error_proto as e:
                if "Authentication failed" in str(e):
                    return False, "认证失败，请检查邮箱和授权码"
                return False, f"POP3错误: {str(e)}"
            except ssl.SSLError as e:
                return False, f"SSL连接错误: {str(e)}"
            except Exception as e:
                return False, f"连接错误: {type(e).__name__}: {str(e)}"
                
        finally:
            # 恢复默认超时
            socket.setdefaulttimeout(None)

    def disconnect(self):
        """断开连接（测试模式下跳过）"""
        if not self.test_mode and self.client:
            self.client.close()

    def _extract_address(self, address_header):
        """从邮件头中提取邮件地址"""
        if not address_header:
            return ""
            
        # 解码邮件头
        decoded = decode_header(address_header)
        # 提取地址部分
        for part, charset in decoded:
            if isinstance(part, bytes):
                part = part.decode(charset or 'utf-8', errors='ignore')
            
            # 提取<email@example.com>格式的地址
            match = re.search(r'<([^>]+)>', part)
            if match:
                return match.group(1)
            
            # 提取纯邮件地址
            if '@' in part:
                return part
                
        return address_header

    def _parse_date(self, date_str):
        """解析邮件日期"""
        if not date_str:
            return datetime.now()
            
        try:
            return datetime.strptime(date_str, "%a, %d %b %Y %H:%M:%S %z")
        except ValueError:
            try:
                return datetime.strptime(date_str.split(' (')[0], "%a, %d %b %Y %H:%M:%S %z")
            except ValueError:
                return datetime.now()

    def _clean_content(self, content):
        """清理邮件内容"""
        if not content:
            return ""
            
        # 移除多余的换行和空格
        content = re.sub(r'\n{3,}', '\n\n', content.strip())
        # 移除HTML标签
        content = re.sub(r'<[^>]+>', '', content)
        return content

    def _clean_html(self, html_content):
        """清理HTML内容"""
        if not html_content:
            return ""
            
        # 移除脚本和样式
        html_content = re.sub(r'<script.*?</script>', '', html_content, flags=re.DOTALL)
        html_content = re.sub(r'<style.*?</style>', '', html_content, flags=re.DOTALL)
        # 移除HTML标签
        html_content = re.sub(r'<[^>]+>', '', html_content)
        # 处理HTML实体
        html_content = re.sub(r'&nbsp;', ' ', html_content)
        html_content = re.sub(r'&lt;', '<', html_content)
        html_content = re.sub(r'&gt;', '>', html_content)
        html_content = re.sub(r'&amp;', '&', html_content)
        # 清理空白
        return self._clean_content(html_content)

    def _create_fallback_email(self, raw_email):
        """创建解析失败时的备用邮件对象"""
        return {
            'subject': '无法解析的邮件',
            'from': 'unknown@example.com',
            'to': '',
            'date': datetime.now(),
            'body': '邮件内容解析失败，原始数据已丢失',
            'summary': '邮件解析失败',
            'attachments': [],
            'is_spam': False
        }

    def _parse_email(self, raw_email):
        """增强版邮件解析方法"""
        try:
            msg = email.message_from_bytes(raw_email)
            
            # 1. 多部分邮件处理
            body = ""
            attachments = []
            
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition", ""))
                
                # 处理附件
                if "attachment" in content_disposition:
                    filename = part.get_filename()
                    if filename:
                        # 解码文件名
                        filename_parts = decode_header(filename)
                        filename = ""
                        for part_str, charset in filename_parts:
                            if isinstance(part_str, bytes):
                                filename += part_str.decode(charset or 'utf-8', errors='ignore')
                            else:
                                filename += part_str
                                
                        # 获取附件内容
                        content = part.get_payload(decode=True)
                        attachments.append({
                            'filename': filename,
                            'content': content,
                            'content_type': content_type,
                            'size': len(content)
                        })
                # 处理正文
                elif content_type == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or 'utf-8'
                        body += payload.decode(charset, errors='ignore')
                elif content_type == "text/html" and not body:
                    # 如果没有纯文本内容，使用HTML内容
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or 'utf-8'
                        body += self._clean_html(payload.decode(charset, errors='ignore'))
            
            # 2. 关键头信息提取
            subject = decode_header(msg.get('subject', ''))[0][0] if msg.get('subject') else "无主题"
            if isinstance(subject, bytes):
                subject = subject.decode('utf-8', errors='ignore')
                
            # 3. 构建邮件对象
            email_data = {
                'message_id': msg.get('message-id') or str(uuid.uuid4()),
                'subject': subject,
                'from': self._extract_address(msg.get('from', '')) if msg.get('from') else "未知发件人",
                'to': self._extract_address(msg.get('to', '')) if msg.get('to') else "",
                'date': self._parse_date(msg.get('date', '')) if msg.get('date') else datetime.now(),
                'body': self._clean_content(body) if body else "无内容",
                'attachments': attachments,
                'is_spam': False,  # 默认为非垃圾邮件
                'user': self.email,  # 添加用户标识
                'raw': raw_email.decode('utf-8', errors='ignore'),  # 保存原始邮件
                'summary': (body[:200] + '...') if len(body) > 200 else body
            }
            
            return email_data
        
        except Exception as e:
            logging.error(f"邮件解析错误: {str(e)}")
            return {
                'message_id': str(uuid.uuid4()),
                'subject': '无法解析的邮件',
                'from': 'unknown@example.com',
                'to': '',
                'date': datetime.now(),
                'body': '邮件内容解析失败',
                'attachments': [],
                'is_spam': False,
                'user': self.email,
                'raw': '解析失败',
                'summary': '邮件解析失败'
            }


if __name__ == "__main__":
    # 测试用例
    print("=== 邮件客户端测试 ===")
    client = MailClient(
        email=os.getenv('QQ_EMAIL'),
        password=os.getenv('QQ_AUTH_CODE'),    # 不是QQ密码，是SMTP授权码
        server="imap.qq.com",  # QQ邮箱IMAP服务器
        protocol="imap",
        use_ssl=True,
        test_mode=False  # 关闭测试模式
    )
    try:
        emails = client.fetch_emails(3, mark_as_read=True)  # 添加mark_as_read参数
        print(f"成功获取 {len(emails)} 封测试邮件:")
        for email in emails:
            status = "垃圾邮件" if email['is_spam'] else "正常邮件"
            print(f"- {email['subject']} ({status})")
    except Exception as e:
        print(f"测试失败: {str(e)}")