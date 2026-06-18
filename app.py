
from math import e
from flask import Flask, request, jsonify, session, redirect, url_for, render_template, Response
from bson.objectid import ObjectId
from flask_bcrypt import Bcrypt
from pymongo import MongoClient
import mail_identification as mi
import train_model as tm
import os
from datetime import timedelta, datetime
import logging
from mail_client import MailClient
import time
import sys
from io import StringIO
import uuid

GLOBAL_PERFORMANCE = {
        'accuracy': 0.0,
        'precision': 0.0,
        'recall': 0.0,
        'f1': 0.0
    }

# 存储用户邮件客户端实例
mail_clients = {}
# 存储上次更新时间
last_updates = {}
# 全局日志缓冲区
LOG_BUFFER = []
LAST_LOG_REQUEST = 0

def update_emails(email):
    """后台更新邮件的函数"""
    while email in mail_clients:
        try:
            mail_client = mail_clients[email]
            mail_client.fetch_emails(limit=20, mark_as_read=False)
            last_updates[email] = datetime.now()
            time.sleep(300)  # 5分钟更新一次
        except Exception as e:
            print(f"邮件更新失败: {str(e)}")
            time.sleep(60)  # 出错后等待1分钟再试

print('http://127.0.0.1:5000')


app = Flask(__name__)
bcrypt = Bcrypt(app)
werkzeug_logger = logging.getLogger('werkzeug')
werkzeug_logger.setLevel(logging.WARNING)  # 隐藏常规访问日志
# 配置
app.secret_key = os.urandom(24)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
app.config['MONGO_URI'] = 'mongodb://localhost:27017/mail_filter'
app.config['TRAINING_PARAMS'] = {
    'ngram_range': (1, 3),
    'max_features': 8000,
    'alpha': 1.0,
    'feature_k': 5000,
    'estimators': [{'type': 'nb', 'alpha': 1.0}, {'type': 'fast_nb', 'alpha': 1.0}],
    'max_used_samples': 120000,
    'test_size': 5000
}

# MongoDB连接
client = MongoClient(app.config['MONGO_URI'])
db = client.mail_filter









@app.route('/')
def index():
    if 'email' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/api/recheck_all_emails', methods=['POST'])
def recheck_all_emails():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
        
    try:
        # 获取用户所有邮件
        emails = list(db.mails.find(
            {'user': session['email']},
            {'_id': 1, 'body': 1}
        ))
        
        if not emails:
            return jsonify({'success': True, 'message': '没有邮件需要重新检查'})
            
        # 批量重新检查邮件
        updated_count = 0
        for email in emails:
            is_spam = mi.emailCheck(email['body'], force_recheck=True)
            result = db.mails.update_one(
                {'_id': email['_id']},
                {'$set': {'is_spam': bool(is_spam)}}
            )
            if result.modified_count > 0:
                updated_count += 1
                
        return jsonify({
            'success': True,
            'updated_count': updated_count,
            'total_emails': len(emails),
            'message': f'成功重新检查 {updated_count}/{len(emails)} 封邮件'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        protocol = request.form.get('protocol', 'imap').lower()
        
        print(f"\n=== 登录请求 ===")
        print(f"邮箱: {email}")
        print(f"协议: {protocol}")
        
        # 根据邮箱类型和协议选择服务器配置
        server_config = {
            'qq.com': {
                'imap': {'server': 'imap.qq.com', 'port': 993},
                'pop3': {'server': 'pop.qq.com', 'port': 995}
            },
            '163.com': {
                'imap': {'server': 'imap.163.com', 'port': 993},
                'pop3': {'server': 'pop.163.com', 'port': 995}
            },
            'gmail.com': {
                'imap': {'server': 'imap.gmail.com', 'port': 993},
                'pop3': {'server': 'pop.gmail.com', 'port': 995}
            }
        }
        
        # 获取邮箱域名
        domain = email.split('@')[-1].lower()
        
        # 获取服务器配置
        if domain in server_config:
            config = server_config[domain][protocol]
            server = config['server']
            port = config['port']
        else:
            # 默认配置
            server = f"{protocol}.{domain}"
            port = 993 if protocol == 'imap' else 995
            
        print(f"服务器配置: {server}:{port}")
        
        # 1. 验证用户存在，不存在则自动创建
        user = db.users.find_one({'email': email})
        if not user:
            print("用户不存在，自动创建新用户")
            hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
            db.users.insert_one({
                'email': email,
                'password': hashed_pw,
                'created_at': datetime.now()
            })
            user = db.users.find_one({'email': email})
        
        # 2. 验证密码
        try:
            if not bcrypt.check_password_hash(user['password'], password):
                print("密码验证失败")
                return render_template('login.html', error='密码错误')
            print("密码验证成功")
        except Exception as e:
            print(f"密码验证异常: {str(e)}")
            return render_template('login.html', error='密码验证异常')
        
        # 3. 测试邮箱连接
        try:
            client = MailClient(
                email=email,
                password=password,
                server=server,
                protocol=protocol,
                port=port,
                use_ssl=True,
                test_mode=False
            )
            
            # 使用新的connect方法，设置15秒超时
            success, error_msg = client.connect(timeout=15)
            
            if success:
                print("邮箱连接成功")
                session['email'] = email
                session['protocol'] = protocol
                
                # 存储邮件客户端实例
                mail_clients[email] = client
                last_updates[email] = datetime.now()
                
                return redirect(url_for('dashboard'))
            else:
                print(f"邮箱连接失败: {error_msg}")
                # 提供更友好的错误提示
                error_messages = {
                    'imap': {
                        'auth_failed': 'IMAP认证失败，请检查邮箱和授权码',
                        'connection_failed': 'IMAP连接失败，请检查网络',
                        'timeout': 'IMAP服务器连接超时，请稍后重试'
                    },
                    'pop3': {
                        'auth_failed': 'POP3认证失败，请检查邮箱和授权码',
                        'connection_failed': 'POP3连接失败，请检查网络',
                        'timeout': 'POP3服务器连接超时，请稍后重试'
                    }
                }
                
                if "认证失败" in error_msg.lower():
                    error = error_messages[protocol]['auth_failed']
                elif "超时" in error_msg:
                    error = error_messages[protocol]['timeout']
                else:
                    error = error_messages[protocol]['connection_failed']
                    
                return render_template('login.html', error=error)
                
        except Exception as e:
            print(f"邮箱连接异常: {type(e).__name__}: {str(e)}")
            return render_template('login.html', 
                                error=f'连接{protocol.upper()}服务器失败，请检查网络或稍后重试')
    
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'email' not in session:
        return redirect(url_for('login'))
    
    # 获取用户邮件统计
    mail_stats = {
        'total': db.mails.count_documents({'user': session['email']}),
        'spam': db.mails.count_documents({'user': session['email'], 'is_spam': True}),
        'ham': db.mails.count_documents({'user': session['email'], 'is_spam': False})
    }
    
    # 获取最近20封正常邮件
    recent_emails = list(db.mails.find(
        {'user': session['email']},
        {'_id': 1, 'subject': 1, 'from': 1, 'date': 1, 'is_spam': 1}
    ).sort('date', -1).limit(20))
    
    return render_template('dashboard.html', 
                         now=datetime.now(),
                         params=app.config['TRAINING_PARAMS'],
                         stats=mail_stats,
                         recent_emails=recent_emails)

@app.route('/api/train', methods=['POST'])
def train_model():
    global GLOBAL_PERFORMANCE
    if 'email' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    print(f"\n=== 训练请求 ===")
    try:
        # 获取训练参数
        params = {
            'method': request.json.get('method', 'tfidf'),
            'alpha': float(request.json.get('alpha', 1.0)),
            'initexcel' : bool(request.json.get('initexcel', True)),
            'ngram_range': tuple(request.json.get('ngram_range', (1, 3))),
            'max_features': int(request.json.get('max_features', 8000)),
            'reextract': bool(request.json.get('reextract', True)),
            'classifier_type': request.json.get('classifier_type', 'nb'),
            'feature_k': int(request.json.get('feature_k', 5000)),
            'params': {'alpha': float(request.json.get('alpha', 1.0)),
                       'estimators': request.json.get('estimators',
                        [{'type': 'nb', 'alpha': 1.0}, {'type': 'fast_nb', 'alpha': 1.0}])
                        },
            'test_size': int(request.json.get('test_size', 5000)),
            'max_used_samples': int(request.json.get('max_used_samples', 120000))

        }
        # 调用训练逻辑
        train_data, test_data = mi.dataPreProcessing(params['initexcel'],
                                                     test_size=params['test_size'],
                                                     max_used_samples=params['max_used_samples'])
        mi.extractFeatureWords(
            train_data['content'],
            method=params['method'],
            ngram_range=params['ngram_range'],
            max_features=params['max_features'],
            reextract=params['reextract']
        )
        mi.BayesTrain(
            train_data['type'],
            classifier_type=params['classifier_type'],
            feature_k=params['feature_k'],
            params=params['params']
        )
        # 获取并返回评估指标
        performance = tm.evaluate_model()
        # 确保性能指标为浮点数
        GLOBAL_PERFORMANCE = {
            'accuracy': float(performance.get('accuracy', 0.0)),
            'precision': float(performance.get('precision', 0.0)),
            'recall': float(performance.get('recall', 0.0)),
            'f1': float(performance.get('f1', 0.0))
        }
        return jsonify({
            'status': 'success',
            'message': '训练完成',
            'performance': GLOBAL_PERFORMANCE
        })
    except Exception as e:
        print(f"训练过程出错: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': str(e),
            'performance': {
                'accuracy': 0.0,
                'precision': 0.0,
                'recall': 0.0,
                'f1': 0.0
            }
        }), 500
    
    
@app.route('/api/evaluate', methods=['POST'])
def evaluate_model():
    global GLOBAL_PERFORMANCE
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
        
    try:
        # 调用评估函数
        performance = tm.evaluate_model()
        
        # 更新全局性能指标
        GLOBAL_PERFORMANCE = {
            'accuracy': float(performance.get('accuracy', 0.0)),
            'precision': float(performance.get('precision', 0.0)),
            'recall': float(performance.get('recall', 0.0)),
            'f1': float(performance.get('f1', 0.0))
        }
        
        return jsonify({
            'success': True,
            'performance': GLOBAL_PERFORMANCE
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/performance')
def get_performance():
    global GLOBAL_PERFORMANCE
    if 'email' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    try:
        # # 确保返回的性能指标格式正确
        # performance = tm.evaluate_model()
        # GLOBAL_PERFORMANCE = {
        #     'accuracy': float(performance.get('accuracy', 0.0)),
        #     'precision': float(performance.get('precision', 0.0)),
        #     'recall': float(performance.get('recall', 0.0)),
        #     'f1': float(performance.get('f1', 0.0))
        # }
        
        # 添加调试日志
        print(f"[性能数据] 返回给前端的数据: {GLOBAL_PERFORMANCE}")
        
        return jsonify(GLOBAL_PERFORMANCE)
    except Exception as e:
        print(f"获取性能指标失败: {str(e)}")
        return jsonify({
            'error': True,
            'message': '获取性能指标失败',
            'accuracy': 0.0,
            'precision': 0.0,
            'recall': 0.0,
            'f1': 0.0
        }), 500

@app.route('/api/classify', methods=['POST'])
def classify_mail():
    if 'email' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    content = request.json.get('content')
    if not content:
        return jsonify({'error': 'No content provided'}), 400
    
    try:
        is_spam = mi.emailCheck(content)
        return jsonify({'is_spam': bool(is_spam)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/logout')
def logout():
    session.pop('email', None)
    return redirect(url_for('login'))

@app.route('/api/get_emails')
def get_emails():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 从数据库获取该用户的邮件
        emails = list(db.mails.find(
            {'user': session['email']},
            {'_id': 0}
        ).sort('date', -1).limit(50))
        
        # 格式化日期
        for email in emails:
            if isinstance(email.get('date'), datetime):
                email['date'] = email['date'].strftime('%Y-%m-%d %H:%M:%S')
        
        return jsonify({
            'success': True,
            'emails': emails,
            'last_update': last_updates.get(session['email'], datetime.now()).strftime('%Y-%m-%d %H:%M:%S')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/emails')
@app.route('/emails/<int:page>')
def email_list(page=1):
    print("\n=== 访问邮件列表路由 ===")
    print(f"用户: {session.get('email', '未登录')}")
    print(f"页码: {page}")
    
    if 'email' not in session:
        print("未登录，重定向到登录页")
        return redirect(url_for('login'))
        
    try:
        # 确保模板文件存在
        template_path = os.path.join('templates', 'email_list.html')
        if not os.path.exists(template_path):
            raise Exception(f"模板文件不存在: {template_path}")
            
        print(f"模板路径验证通过: {template_path}")
        
        # 获取过滤类型参数
        filter_type = request.args.get('filter', 'ham')
        per_page = 20
        skip = (page - 1) * per_page
        
        # 构建查询条件
        query = {'user': session['email']}
        if filter_type == 'spam':
            query['is_spam'] = True
        elif filter_type == 'ham':
            query['is_spam'] = False
        
        # 获取各类型邮件数量
        total_count = db.mails.count_documents({'user': session['email']})
        spam_count = db.mails.count_documents({'user': session['email'], 'is_spam': True})
        ham_count = db.mails.count_documents({'user': session['email'], 'is_spam': False})
        
        # 获取当前过滤类型的邮件总数
        filtered_count = db.mails.count_documents(query)
        total_pages = (filtered_count + per_page - 1) // per_page
        
        # 获取当前页的邮件
        emails = list(db.mails.find(
            query,
            {
                '_id': 1, 
                'subject': 1, 
                'from': 1, 
                'date': 1, 
                'is_spam': 1, 
                'attachments': 1
            }
        ).sort('date', -1)  # 按日期降序排序
        .skip(skip)         # 跳过前面的文档
        .limit(per_page))   # 限制返回数量
        
        print(f"成功获取 {len(emails)} 封邮件")
        
        return render_template('email_list.html',
                            emails=emails,
                            page=page,
                            total_pages=total_pages,
                            filter_type=filter_type,
                            total_count=total_count,
                            spam_count=spam_count,
                            ham_count=ham_count,
                            now=datetime.now())
    except Exception as e:
        print(f"邮件列表路由错误: {str(e)}")
        return render_template('error.html', 
                            message="加载邮件列表失败",
                            error=str(e)), 500
    

@app.route('/api/email_detail/<email_id>')
def email_detail(email_id):
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 从数据库获取指定ID的邮件
        email = db.mails.find_one(
            {
                'user': session['email'],
                'message_id': email_id
            },
            {'_id': 0}
        )
        
        if not email:
            return jsonify({'error': '邮件不存在'}), 404
            
        # 格式化日期
        if isinstance(email.get('date'), datetime):
            email['date'] = email['date'].strftime('%Y-%m-%d %H:%M:%S')
            
        return jsonify({
            'success': True,
            'email': email
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/email_detail/<email_id>')
def render_email_detail(email_id):
    if 'email' not in session:
        return redirect(url_for('login'))
    
    try:
        # 从数据库获取邮件
        email = db.mails.find_one(
            {'user': session['email'], '_id': ObjectId(email_id)},
            {'_id': 1, 'subject': 1, 'from': 1, 'to': 1, 'date': 1, 
             'is_spam': 1, 'body': 1, 'attachments': 1, 'message_id': 1, 'raw': 1}
        )
        
        if not email:
            return render_template('error.html', message="邮件不存在"), 404
            
        return render_template('email_detail.html', email=email)
    except Exception as e:
        return render_template('error.html', message="加载邮件详情失败", error=str(e)), 500

@app.route('/download_attachment')
def download_attachment():
    if 'email' not in session:
        return redirect(url_for('login'))
    
    try:
        email_id = request.args.get('email_id')
        filename = request.args.get('filename')
        
        email = db.mails.find_one(
            {'user': session['email'], '_id': ObjectId(email_id)},
            {'attachments': 1}
        )
        
        if not email:
            return render_template('error.html', message="邮件不存在"), 404
            
        attachment = next((a for a in email.get('attachments', []) if a['filename'] == filename), None)
        
        if not attachment:
            return render_template('error.html', message="附件不存在"), 404
            
        response = Response(
            attachment['content'],
            mimetype=attachment.get('content_type', 'application/octet-stream')
        )
        response.headers['Content-Disposition'] = f'attachment; filename={filename}'
        return response
        
    except Exception as e:
        return render_template('error.html', message="下载附件失败", error=str(e)), 500

@app.route('/api/update_classification', methods=['POST'])
def update_classification():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
        
    try:
        data = request.get_json()
        email_id = data.get('email_id')
        is_spam = data.get('is_spam')
        
        if email_id is None or is_spam is None:
            return jsonify({'error': '参数不完整'}), 400
            
        # 更新邮件分类
        result = db.mails.update_one(
            {
                'user': session['email'],
                'message_id': email_id
            },
            {
                '$set': {'is_spam': bool(is_spam)}
            }
        )
        
        if result.modified_count == 0:
            return jsonify({'error': '邮件不存在或未修改'}), 404
            
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/fetch_emails')
def fetch_emails():
    """手动获取邮件API"""
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        email = session['email']
        if email not in mail_clients:
            return jsonify({'error': '邮件客户端未初始化'}), 400
            
        mail_client = mail_clients[email]
        
        # 处理接收全部邮件的请求
        if request.args.get('all') == 'true':
            # 获取全部邮件，不使用limit参数
            fetched_count = mail_client.fetch_emails(get_all=True)
        else:
            # 处理接收指定数量邮件的请求
            limit = int(request.args.get('limit', 20))
            limit = min(limit, 100)  # 限制最大获取数量
            fetched_count = mail_client.fetch_emails(limit=limit, mark_as_read=False)
            
        last_updates[email] = datetime.now()
        
        return jsonify({
            'success': True,
            'fetched_count': fetched_count,
            'last_update': last_updates[email].strftime('%Y-%m-%d %H:%M:%S')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/clear_cache', methods=['POST'])
def clear_cache():
    """清空邮件缓存API"""
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        email = session['email']
        # 从数据库删除该用户的所有邮件
        result = db.mails.delete_many({'user': email})
        
        # 更新最后更新时间
        last_updates[email] = datetime.now()
        
        return jsonify({
            'success': True,
            'deleted_count': result.deleted_count
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recent_emails')
def recent_emails():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 从数据库获取最近邮件，明确排除二进制内容字段
        emails = list(db.mails.find(
            {'user': session['email'], 'is_spam': False},
            {
                '_id': 1,
                'subject': 1,
                'from': 1,
                'to': 1,
                'date': 1,
                'is_spam': 1,
                'message_id': 1,
                'summary': 1,
                'attachments': {'$slice': 1}  # 只获取第一个附件信息
            }
        ).sort('date', -1).limit(10))
        
        # 准备可序列化的邮件数据
        serializable_emails = []
        for email in emails:
            # 转换ObjectId和日期
            email_data = {
                '_id': str(email['_id']),
                'subject': email.get('subject', '无主题'),
                'from': email.get('from', '未知发件人'),
                'to': email.get('to', ''),
                'date': email.get('date', datetime.now()).strftime('%Y-%m-%d %H:%M:%S'),
                'is_spam': email.get('is_spam', False),
                'message_id': email.get('message_id', ''),
                'summary': email.get('summary', '')
            }
            
            # 处理附件信息 - 确保不包含二进制内容
            if 'attachments' in email and email['attachments']:
                attachment = email['attachments'][0]
                email_data['attachment'] = {
                    'filename': attachment.get('filename', ''),
                    'size': attachment.get('size', 0),
                    'content_type': attachment.get('content_type', 'application/octet-stream')
                }
                # 明确排除二进制内容
                if 'content' in attachment:
                    del attachment['content']
            
            serializable_emails.append(email_data)
        
        return jsonify({
            'success': True,
            'emails': serializable_emails,
            'last_update': last_updates.get(session['email'], datetime.now()).strftime('%Y-%m-%d %H:%M:%S')
        })
    except Exception as e:
        logging.error(f"获取最近邮件失败: {str(e)}")
        return jsonify({
            'success': False,
            'error': '获取邮件列表失败',
            'details': str(e)
        }), 500

@app.route('/api/download_attachment/<email_id>/<int:attachment_index>', endpoint='api_download_attachment')
def api_download_attachment(email_id, attachment_index):
    """下载邮件附件"""
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
        
    try:
        # 从数据库获取邮件
        email = db.mails.find_one({
            'user': session['email'],
            'message_id': email_id
        })
        
        if not email:
            return jsonify({'error': '邮件不存在'}), 404
            
        # 检查附件是否存在
        attachments = email.get('attachments', [])
        if not attachments or attachment_index >= len(attachments):
            return jsonify({'error': '附件不存在'}), 404
            
        attachment = attachments[attachment_index]
        
        # 获取附件内容
        content = attachment.get('content', b'')
        if not isinstance(content, bytes):
            content = content.encode('utf-8')
        
        # 设置响应头
        headers = {
            'Content-Type': attachment.get('content_type', 'application/octet-stream'),
            'Content-Disposition': f'attachment; filename="{attachment["filename"]}"',
            'Content-Length': str(len(content))
        }
        
        return Response(content, headers=headers)
        
    except Exception as e:
        logging.error(f"下载附件失败: {str(e)}")
        return jsonify({'error': f'下载附件失败: {str(e)}'}), 500


@app.route('/api/logs')
def get_logs():
    """获取系统日志API"""
    global LAST_LOG_REQUEST
    
    # 节流控制 - 每秒最多处理5个请求
    current_time = time.time()
    if current_time - LAST_LOG_REQUEST < 0.2:  # 200ms
        return jsonify({'logs': []})
    
    LAST_LOG_REQUEST = current_time
    
    if 'email' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    # 返回最新的100条日志
    start_index = max(0, len(LOG_BUFFER) - 100)
    return jsonify({
        'logs': LOG_BUFFER[start_index:]
    })

@app.route('/api/logs/clear', methods=['POST'])
def clear_logs():
    """清空日志API"""
    if 'email' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    global LOG_BUFFER
    LOG_BUFFER.clear()
    return jsonify({'success': True})
@app.route('/api/drafts', methods=['POST'])
def create_draft():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 处理表单数据
        form_data = request.form
        draft_data = {
            'user': session['email'],
            'to': form_data.get('to', ''),
            'subject': form_data.get('subject', '无主题'),
            'body': form_data.get('body', ''),
            'created_at': datetime.now(),
            'updated_at': datetime.now(),
            'message_id': str(uuid.uuid4())  # 生成唯一ID
        }
        
        # 处理附件
        attachments = []
        if 'attachments' in request.files:
            files = request.files.getlist('attachments')
            for file in files:
                if file.filename:
                    attachments.append({
                        'filename': file.filename,
                        'content': file.read(),
                        'content_type': file.content_type,
                        'size': len(file.read())
                    })
        
        draft_data['attachments'] = attachments
        
        # 插入数据库
        result = db.drafts.insert_one(draft_data)
        
        return jsonify({
            'success': True,
            'draft_id': str(result.inserted_id),
            'message': '草稿保存成功'
        })
    except Exception as e:
        return jsonify({
            'error': str(e),
            'message': '保存草稿失败'
        }), 500

@app.route('/api/drafts', methods=['GET'])
def get_drafts():
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 获取分页参数并验证
        try:
            page = max(1, int(request.args.get('page', 1)))
            per_page = min(50, max(1, int(request.args.get('per_page', 10))))
        except ValueError:
            return jsonify({'error': '无效的分页参数'}), 400
        
        skip = (page - 1) * per_page
        
        # 查询条件：只获取当前用户的草稿
        query = {'user': session['email']}
        
        # 投影：只返回需要的字段
        projection = {
            '_id': 1,
            'subject': 1,
            'to': 1,
            'body': 1,
            'created_at': 1,
            'updated_at': 1,
            'attachments': {'$slice': 1}  # 只返回第一个附件信息
        }
        
        # 获取草稿总数用于分页
        total_drafts = db.drafts.count_documents(query)
        total_pages = max(1, (total_drafts + per_page - 1) // per_page)
        
        # 查询草稿列表
        drafts_cursor = db.drafts.find(query, projection)
        drafts = list(drafts_cursor
            .sort('updated_at', -1)  # 按更新时间降序
            .skip(skip)
            .limit(per_page))
        
        # 转换ObjectId和日期格式
        serialized_drafts = []
        for draft in drafts:
            serialized_draft = {
                'id': str(draft['_id']),
                'subject': draft.get('subject', '无主题'),
                'to': draft.get('to', ''),
                'body': draft.get('body', ''),
                'created_at': draft['created_at'].strftime('%Y-%m-%d %H:%M:%S'),
                'updated_at': draft['updated_at'].strftime('%Y-%m-%d %H:%M:%S')
            }
            
            # 处理附件信息
            if 'attachments' in draft and draft['attachments']:
                attachment = draft['attachments'][0]
                serialized_draft['has_attachments'] = True
                serialized_draft['attachment_name'] = attachment.get('filename', '未命名文件')
                serialized_draft['attachment_size'] = attachment.get('size', 0)
            else:
                serialized_draft['has_attachments'] = False
                
            serialized_drafts.append(serialized_draft)
            
        return jsonify({
            'success': True,
            'drafts': serialized_drafts,
            'total': total_drafts,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages
        })
    except ValueError as e:
        return jsonify({
            'error': '参数错误',
            'message': '页码和每页数量必须是正整数'
        }), 400
    except Exception as e:
        return jsonify({
            'error': str(e),
            'message': '获取草稿列表失败'
        }), 500

@app.route('/api/drafts/<draft_id>', methods=['GET'])
def get_draft(draft_id):
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        draft = db.drafts.find_one(
            {'_id': ObjectId(draft_id), 'user': session['email']},
            {'_id': 0, 'user': 0}
        )
        
        if not draft:
            return jsonify({'error': '草稿不存在'}), 404
            
        # 转换日期格式
        draft['created_at'] = draft['created_at'].strftime('%Y-%m-%d %H:%M:%S')
        draft['updated_at'] = draft['updated_at'].strftime('%Y-%m-%d %H:%M:%S')
        
        return jsonify({
            'success': True,
            'draft': draft
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/drafts/<draft_id>', methods=['PUT'])
def update_draft(draft_id):
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        data = request.get_json()
        update_data = {
            'to': data.get('to', ''),
            'subject': data.get('subject', '无主题'),
            'body': data.get('body', ''),
            'attachments': data.get('attachments', []),
            'updated_at': datetime.now()
        }
        
        result = db.drafts.update_one(
            {'_id': ObjectId(draft_id), 'user': session['email']},
            {'$set': update_data}
        )
        
        if result.modified_count == 0:
            return jsonify({'error': '草稿不存在或未修改'}), 404
            
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/drafts/<draft_id>', methods=['DELETE'])
def delete_draft(draft_id):
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        result = db.drafts.delete_one(
            {'_id': ObjectId(draft_id), 'user': session['email']}
        )
        
        if result.deleted_count == 0:
            return jsonify({'error': '草稿不存在'}), 404
            
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/drafts/<draft_id>/attachments/<int:attachment_index>')
def download_draft_attachment(draft_id, attachment_index):
    """下载草稿附件"""
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
        
    try:
        # 从数据库获取草稿
        draft = db.drafts.find_one({
            '_id': ObjectId(draft_id),
            'user': session['email']
        })
        
        if not draft:
            return jsonify({'error': '草稿不存在'}), 404
            
        # 检查附件是否存在
        attachments = draft.get('attachments', [])
        if not attachments or attachment_index >= len(attachments):
            return jsonify({'error': '附件不存在'}), 404
            
        attachment = attachments[attachment_index]
        
        # 获取附件内容
        content = attachment.get('content', b'')
        if not isinstance(content, bytes):
            content = content.encode('utf-8')
        
        # 设置响应头
        headers = {
            'Content-Type': attachment.get('content_type', 'application/octet-stream'),
            'Content-Disposition': f'attachment; filename="{attachment["filename"]}"',
            'Content-Length': str(len(content))
        }
        
        return Response(content, headers=headers)
        
    except Exception as e:
        return jsonify({'error': f'下载附件失败: {str(e)}'}), 500

@app.route('/compose')
def compose_email():
    if 'email' not in session:
        return redirect(url_for('login'))
    return render_template('compose_email.html')

@app.route('/api/send_email', methods=['POST'])
def send_email():
    """发送邮件API"""
    if 'email' not in session:
        return jsonify({'error': '未登录'}), 401
    
    try:
        # 获取表单数据
        to = request.form.get('to')
        subject = request.form.get('subject', '无主题')
        body = request.form.get('body', '')
        
        # 验证必填字段
        if not to:
            return jsonify({'error': '收件人不能为空'}), 400
            
        # 处理附件
        attachments = []
        if 'attachments' in request.files:
            files = request.files.getlist('attachments')
            for file in files:
                if file.filename:
                    attachments.append({
                        'filename': file.filename,
                        'content': file.read()
                    })
        
        # 获取邮件客户端
        email = session['email']
        if email not in mail_clients:
            return jsonify({'error': '邮件客户端未初始化'}), 400
            
        # 发送邮件
        success, error = mail_clients[email].send_email(to, subject, body, attachments)
        
        if success:
            return jsonify({
                'success': True,
                'message': '邮件发送成功'
            })
        else:
            return jsonify({
                'error': error,
                'message': '邮件发送失败'
            }), 500
            
    except Exception as e:
        return jsonify({
            'error': str(e),
            'message': '邮件发送失败'
        }), 500

@app.route('/drafts')
def drafts():
    if 'email' not in session:
        return redirect(url_for('login'))
    return render_template('drafts.html')




def init_qq_user(qq_email, app_specific_password):
    """Initialize or update QQ email user in database."""
    db.users.update_one(
        {'email': qq_email},
        {'$set': {'password': bcrypt.generate_password_hash(app_specific_password).decode('utf-8')}},
        upsert=True
    )

class OutputLogger:
    def __init__(self):
        self.buffer = StringIO()
        self.original_stdout = sys.stdout
        sys.stdout = self
        
    def write(self, message):
        if message.strip():  # 忽略空行
            LOG_BUFFER.append(message.strip())  # 去掉时间戳
        # 限制日志数量
        if len(LOG_BUFFER) > 1000:
            LOG_BUFFER.pop(0)
        self.buffer.write(message)
        
    def flush(self):
        self.buffer.flush()

# 初始化输出重定向
output_logger = OutputLogger()

# 后台捕获线程
# 修改capture_loop函数
def capture_loop():
    while True:
        output = output_logger.buffer.getvalue()
        if output:
            for line in output.splitlines():
                if line.strip():  # 忽略空行
                    LOG_BUFFER.append(line.strip())  # 去掉时间戳
            output_logger.buffer.seek(0)
            output_logger.buffer.truncate(0)
        # 限制日志数量
        while len(LOG_BUFFER) > 1000:
            LOG_BUFFER.pop(0)
        time.sleep(0.5)

# 启动捕获线程
# threading.Thread(target=capture_loop, daemon=True).start()


if __name__ == '__main__':
    mi.checkData()
        # 配置日志记录
    # logging.basicConfig(
    #     filename='app.log',
    #     level=logging.DEBUG,
    #     format='%(asctime)s - %(levelname)s - %(message)s'
    # )
    # 统一使用5000端口

    app.run(host='0.0.0.0', port=5000, debug=True)


# if __name__ == '__main__':
#     # 统一使用5000端口
#     app.run(host='0.0.0.0', port=5000, debug=True)