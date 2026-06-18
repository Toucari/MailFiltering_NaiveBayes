
import imaplib
import os
import poplib
import email
import ssl
import socket
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.header import decode_header
from pymongo import MongoClient
import mail_identification as mi
from datetime import datetime
import re
import uuid
import logging
import random
from data_process import process_email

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
        self.last_fetched_uid = None  # IMAP: 记录最后获取的邮件UID
        self.last_fetched_count = 0    # POP3: 记录已获取的邮件数量
        
        if test_mode:
            print('[测试模式] 将使用模拟数据，不会连接真实邮件服务器')

    def fetch_emails(self, limit=50, mark_as_read=False, get_all=False):
        """
        获取邮件列表
        :param limit: 单次最大获取数量(当get_all=False时生效)
        :param mark_as_read: 是否标记为已读
        :param get_all: 是否获取全部邮件(忽略limit参数)
        :return: 实际获取的邮件数量
        :raises: RuntimeError 如果测试模式下无法生成邮件或连接失败
        """
        if self.test_mode:
            print(f'[测试模式] 生成 {limit} 封模拟邮件')
            emails = self._get_test_emails(limit if not get_all else 100)  # 测试模式下获取全部设为100封
            if not emails or len(emails) == 0:
                raise RuntimeError('测试模式未能生成模拟邮件')
            
            # 存储测试邮件到数据库
            for email in emails:
                self.db.mails.update_one(
                    {'user': self.email, 'subject': email['subject'], 'date': email['date']},
                    {'$set': email},
                    upsert=True
                )
            return len(emails)
        
        if not self.client:
            raise RuntimeError('未连接到邮件服务器')
            
        try:
            fetched_count = 0
            if self.protocol == 'imap':
                # 搜索所有邮件
                _, message_numbers = self.client.search(None, 'ALL')
                message_numbers = message_numbers[0].split()
                
                # 计算实际要获取的邮件数量
                total_messages = len(message_numbers)
                if get_all:
                    limit = total_messages
                else:
                    limit = min(limit, total_messages)
                
                print(f"准备获取邮件: 总数={total_messages}, 本次获取={'全部' if get_all else limit}封")
                
                # 从最新的邮件开始获取
                for num in reversed(message_numbers[:limit]):
                    _, msg_data = self.client.fetch(num, '(RFC822)')
                    email_body = msg_data[0][1]
                    
                    # 解析邮件
                    email_data = self._parse_email(email_body)
                    
                    # 检查是否解析失败
                    if '无法解析的邮件' in email_data['subject'] or '邮件解析失败' in email_data['summary']:
                        print(f"跳过解析失败的邮件: {email_data['subject']}")
                        continue
                    
                    # 使用邮件识别模块判断是否为垃圾邮件
                    is_spam = mi.emailCheck(email_data['body'])
                    email_data['is_spam'] = bool(is_spam)
                    
                    # 如果需要标记为已读
                    if mark_as_read:
                        self.client.store(num, '+FLAGS', '\\Seen')
                    
                    # 存储到MongoDB
                    email_data['user'] = self.email
                    result = self.db.mails.update_one(
                        {
                            'user': self.email,
                            'message_id': email_data['message_id']
                        },
                        {'$set': email_data},
                        upsert=True
                    )
                    
                    if result.upserted_id or result.modified_count > 0:
                        fetched_count += 1
                    
            elif self.protocol == 'pop3':
                # 获取邮件数量
                num_messages = len(self.client.list()[1])
                if get_all:
                    start_idx = 1
                    limit = num_messages
                else:
                    start_idx = max(1, num_messages - limit + 1)
                    limit = min(limit, num_messages)
                
                print(f"准备获取邮件: 总数={num_messages}, 本次获取={'全部' if get_all else limit}封")
                
                for i in range(start_idx, start_idx + limit):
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
                    result = self.db.mails.update_one(
                        {'user': self.email, 'subject': email_data['subject'], 'date': email_data['date']},
                        {'$set': email_data},
                        upsert=True
                    )
                    
                    if result.upserted_id or result.modified_count > 0:
                        fetched_count += 1
            
            print(f"实际获取并存储了 {fetched_count} 封邮件")
            return fetched_count
            
        except Exception as e:
            print(f"获取邮件失败: {str(e)}")
            raise RuntimeError(f"获取邮件失败: {str(e)}")

    def _get_test_emails(self, limit):
        """生成测试用模拟邮件（确保所有邮件都能被正确解析）"""
        test_emails = [
            # 正常邮件模板
            {
                'subject': "系统升级维护通知",
                'content': "尊敬的客户，系统将于今晚12点进行升级维护，预计耗时2小时。",
                'is_spam': False
            },
            {
                'subject': f"订单 #{random.randint(10000,99999)} 发货通知",
                'content': f"您的订单已通过{random.choice(['顺丰','中通','圆通'])}快递发货，预计{random.randint(1,5)}天内送达。",
                'is_spam': False
            },
            {
                'subject': f"{random.choice(['项目评审','产品讨论'])}会议邀请",
                'content': f"邀请您参加{random.choice(['明天','下周'])}的{random.choice(['项目评审','产品讨论'])}会议，时间{random.choice(['上午10点','下午2点','下午4点'])}，会议室{random.choice(['A','B','C'])}。",
                'is_spam': False
            },
            # 垃圾邮件模板
            {
                'subject': f"{random.choice(['限时优惠','特价促销'])}通知",
                'content': f"点击链接立即{random.choice(['领取','抢购'])}！{random.choice(['限时优惠','最后机会'])}",
                'is_spam': True
            },
            {
                'subject': "账户安全提醒",
                'content': "您的账户有异常登录，请立即验证身份。",
                'is_spam': True
            },
            {
                'subject': "发票开具通知",
                'content': "您最近的消费发票已开具完成，请查收附件。",
                'is_spam': False
            },
            {
                'subject': "月度报告",
                'content': "请查收本月的业务报告和分析数据。",
                'is_spam': False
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

    def send_email(self, to, subject, body, attachments=None):
        """
        发送邮件
        :param to: 收件人邮箱地址
        :param subject: 邮件主题
        :param body: 邮件正文
        :param attachments: 附件列表，每个附件为字典，包含 filename 和 content
        :return: (bool, str) 发送是否成功和错误信息
        """
        if self.test_mode:
            print("[测试模式] 模拟发送邮件")
            return True, None

        try:
            # 创建邮件对象
            msg = MIMEMultipart()
            msg['From'] = self.email
            msg['To'] = to
            msg['Subject'] = subject

            # 添加正文
            msg.attach(MIMEText(body, 'plain', 'utf-8'))

            # 处理附件
            if attachments:
                for attachment in attachments:
                    if not isinstance(attachment, dict) or 'filename' not in attachment or 'content' not in attachment:
                        continue
                    
                    part = MIMEBase('application', 'octet-stream')
                    part.set_payload(attachment['content'])
                    email.encoders.encode_base64(part)
                    part.add_header(
                        'Content-Disposition',
                        f'attachment; filename="{attachment["filename"]}"'
                    )
                    msg.attach(part)

            # 根据邮箱类型选择SMTP服务器
            smtp_server = None
            smtp_port = None
            if '@qq.com' in self.email:
                smtp_server = 'smtp.qq.com'
                smtp_port = 465
            elif '@gmail.com' in self.email:
                smtp_server = 'smtp.gmail.com'
                smtp_port = 587
            elif '@163.com' in self.email:
                smtp_server = 'smtp.163.com'
                smtp_port = 465
            else:
                # 尝试从IMAP/POP3服务器推断SMTP服务器
                smtp_server = f"smtp.{self.server.split('.')[-2]}.{self.server.split('.')[-1]}"
                smtp_port = 465 if self.use_ssl else 25

            # 连接SMTP服务器并发送邮件
            try:
                if self.use_ssl:
                    server = smtplib.SMTP_SSL(smtp_server, smtp_port)
                else:
                    server = smtplib.SMTP(smtp_server, smtp_port)
                    server.starttls()

                server.login(self.email, self.password)
                server.send_message(msg)
                server.quit()
                print(f"[邮件发送] 成功发送邮件给 {to}")
                return True, None

            except smtplib.SMTPAuthenticationError:
                return False, "SMTP认证失败，请检查邮箱地址和授权码"
            except smtplib.SMTPRecipientsRefused:
                return False, "收件人地址无效"
            except smtplib.SMTPException as e:
                return False, f"SMTP错误: {str(e)}"
            except Exception as e:
                return False, f"发送邮件时发生错误: {str(e)}"

        except Exception as e:
            return False, f"准备邮件时发生错误: {str(e)}"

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

    def delete_emails(self, message_ids):
        """
        删除指定邮件
        参数:
            message_ids: 要删除的邮件ID列表
        返回:
            bool: 是否成功删除至少一封邮件
        """
        if not message_ids:
            print("[邮件删除] 警告：未提供要删除的邮件ID")
            return False
            
        deleted_count = 0
        try:
            if self.protocol == 'imap':
                # 选择收件箱
                self.client.select('INBOX')
                
                # 遍历要删除的邮件
                for msg_id in message_ids:
                    try:
                        # 标记邮件为已删除
                        typ, data = self.client.store(msg_id, '+FLAGS', '\\Deleted')
                        if typ == 'OK':
                            # 从数据库删除对应记录
                            result = self.db.mails.delete_one({
                                'user': self.email,
                                'message_id': msg_id
                            })
                            if result.deleted_count > 0:
                                deleted_count += 1
                                print(f"[邮件删除] 成功标记邮件 {msg_id} 为已删除")
                    except Exception as e:
                        print(f"[邮件删除] 删除邮件 {msg_id} 失败: {str(e)}")
                        continue
                
                # 执行批量删除
                self.client.expunge()
                print(f"[邮件删除] 完成，成功删除 {deleted_count}/{len(message_ids)} 封邮件")
                
            elif self.protocol == 'pop3':
                print("[邮件删除] 警告：POP3协议不支持选择性删除邮件")
            
            return deleted_count > 0
            
        except Exception as e:
            print(f"[邮件删除] 严重错误: {str(e)}")
            return False
        finally:
            # 确保连接状态正常
            try:
                if hasattr(self, 'client') and self.client:
                    if self.protocol == 'imap':
                        self.client.close()
                    self.client.logout()
            except Exception as e:
                print(f"[邮件删除] 清理连接时出错: {str(e)}")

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
                        body += payload.decode(charset, errors='ignore')
            
            # 2. 关键头信息提取
            subject = decode_header(msg.get('subject', ''))[0][0] if msg.get('subject') else "无主题"
            if isinstance(subject, bytes):
                subject = subject.decode('utf-8', errors='ignore')
                
            # 3. 构建邮件对象
            # 使用process_email处理邮件内容
            processed_body = process_email(body) if body else "无内容"
            
            email_data = {
                'message_id': msg.get('message-id') or str(uuid.uuid4()),
                'subject': subject,
                'from': self._extract_address(msg.get('from', '')) if msg.get('from') else "未知发件人",
                'to': self._extract_address(msg.get('to', '')) if msg.get('to') else "",
                'date': self._parse_date(msg.get('date', '')) if msg.get('date') else datetime.now(),
                'body': processed_body,
                'body_is_html': False,  # 处理后都是纯文本
                'attachments': attachments,
                'is_spam': False,  # 默认为非垃圾邮件
                'user': self.email,  # 添加用户标识
                'raw': raw_email.decode('utf-8', errors='ignore'),  # 保存原始邮件
                'summary': (processed_body[:200] + '...') if len(processed_body) > 200 else processed_body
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
        password=os.getenv('QQ_AUTH_CODE'),  # 不是QQ密码，是SMTP授权码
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