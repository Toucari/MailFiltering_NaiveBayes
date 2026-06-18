# tasks.py
from apscheduler.schedulers.background import BackgroundScheduler

def fetch_job():
    with app.app_context():
        try:
            user = get_current_user()
            client = MailClient(**user['mail_config'])
            client.fetch_emails(app.config['MAX_FETCH_SIZE'])
        except Exception as e:
            app.logger.error(f"定时任务失败: {str(e)}")

scheduler = BackgroundScheduler()
scheduler.add_job(fetch_job, 'interval', seconds=app.config['MAIL_FETCH_INTERVAL'])
scheduler.start()
