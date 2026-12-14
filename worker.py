from collect import *
import smtplib,shutil
from email.message import EmailMessage
from apscheduler.schedulers.blocking import BlockingScheduler
from engine import domains

def notify():
    days={int(n) for n in os.getenv('DAYS','30,15,7,3,1').split(',')}
    with db() as c:
        for g in calls():
            if os.getenv('INTEREST') and not domains(os.environ['INTEREST'])&domains(g['title']+' '+' '.join(g['evidence'])): continue
            left=(dt.datetime.fromisoformat(g['end']).date()-now().date()).days
            messages=list(c.execute('select created,message from events where id=?',(g['id'],)))
            if left in days:messages.append((g['end'],f'Deadline in {left} days'))
            for when,msg in messages:
                token=g['id']+when+msg
                if not os.getenv('SMTP_TO') or c.execute('select 1 from sent where token=?',(token,)).fetchone():continue
                mail=EmailMessage()
                mail['From']=os.environ['SMTP_FROM'];mail['To']=os.environ['SMTP_TO']
                mail['Subject']='P3 • '+msg+' • '+g['title']
                mail.set_content(g['url']+'\nDeadline '+g['end']+'\nChecked '+g['checked'])
                with smtplib.SMTP_SSL(os.environ['SMTP_HOST'],465,timeout=20) as smtp:
                    smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD']);smtp.send_message(mail)
                c.execute('insert into sent values(?)',(token,))
                c.commit()
def daily():
    with db() as c,sqlite3.connect(DATA/'backup.db') as backup:c.backup(backup)
    notify()
def cycle():
    refresh();notify()
if __name__=='__main__':
    scheduler=BlockingScheduler(timezone=IST)
    scheduler.add_job(cycle,'interval',hours=12,next_run_time=now())
    scheduler.add_job(daily,'cron',hour=8)
    scheduler.start()
