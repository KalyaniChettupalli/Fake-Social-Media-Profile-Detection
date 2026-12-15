from flask import Flask, render_template, request, redirect, url_for, session
from pymongo import MongoClient
import datetime
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from functools import wraps

app = Flask(__name__)
app.secret_key = 'fake_profile_detection_secure_key'

MONGO_URI = 'your_mongodb_atlas_connection_string'
DB_DETECTION = 'social_media_fake_detection'
client = MongoClient(MONGO_URI)
db = client[DB_DETECTION]

signup_requests = db['signup_requests']
users = db['users']
profile_logs = db['profile_logs']

def login_required_user(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session or session.get('role') != 'user':
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def login_required_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session or session.get('role') != 'admin':
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def home():
    return render_template('home.html', year=datetime.datetime.now().year)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    message = None
    if request.method == 'POST':
        username = request.form['username']
        name = request.form['name']
        email = request.form['email']
        mobile = request.form['mobile']
        password = request.form['password']

        if signup_requests.find_one({'username': username}) or users.find_one({'username': username}):
            message = 'Signup request or user account already exists.'
        else:
            signup_requests.insert_one({
                'username': username,
                'name': name,
                'email': email,
                'mobile': mobile,
                'password': password
            })
            message = 'Signup request sent. Wait for administrator validation.'
    return render_template('signup.html', message=message)

@app.route('/login', methods=['GET', 'POST'])
def login():
    message = None
    if request.method == 'POST':
        login_type = request.form.get('login_type')
        if login_type == 'user':
            username = request.form['username']
            password = request.form['password']
            user_data = users.find_one({'username': username, 'password': password})
            if user_data:
                session['user'] = username
                session['role'] = 'user'
                return redirect(url_for('dashboard'))
            else:
                message = 'Invalid credentials or validation pending.'
        elif login_type == 'admin':
            admin_user = request.form['username']
            password = request.form['password']
            # Real applications should use hashed passwords stored securely
            if admin_user == 'admin' and password == 'secure_admin_password_placeholder':
                session['user'] = 'admin'
                session['role'] = 'admin'
                return redirect(url_for('admin_dashboard'))
            else:
                message = 'Invalid admin credentials.'
    return render_template('login.html', message=message)

@app.route('/dashboard', methods=['GET', 'POST'])
@login_required_user
def dashboard():
    username = session['user']
    user_data = users.find_one({'username': username})
    user_name = user_data['name'] if user_data else ''
    result = None

    if request.method == 'POST':
        followers = int(request.form['followers'])
        following = int(request.form['following'])
        posts = int(request.form['posts'])
        bio_length = int(request.form['bio_length'])
        verified = int(request.form['verified'])
        target_url = request.form['profile_url']

        is_fake = 1 if (followers < 50 and following > 500) or (bio_length == 0 and verified == 0) else 0
        status = "Fake Profile" if is_fake == 1 else "Genuine Profile"

        today = datetime.datetime.now().strftime('%Y-%m-%d')
        profile_logs.insert_one({
            'username': username,
            'profile_url': target_url,
            'date': today,
            'metrics': {'followers': followers, 'following': following, 'posts': posts},
            'status': status
        })
        result = f"Analysis Complete: Mapped as {status}"
    return render_template('dashboard.html', user_name=user_name, result=result)

@app.route('/dashboard/history')
@login_required_user
def tracking_directory():
    username = session['user']
    records = []
    for log in profile_logs.find({'username': username}).sort('date', -1):
        records.append({
            'profile_url': log['profile_url'],
            'date': log['date'],
            'status': log['status']
        })
    return render_template('history.html', detection_records=records)

@app.route('/admin_dashboard')
@login_required_admin
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/admin/requests', methods=['GET', 'POST'])
@login_required_admin
def admin_requests():
    message = None
    if request.method == 'POST':
        username = request.form['username']
        action = request.form['action']
        req = signup_requests.find_one({'username': username})
        if req:
            if action == 'approve':
                users.insert_one({
                    'username': req['username'],
                    'name': req['name'],
                    'email': req['email'],
                    'mobile': req['mobile'],
                    'password': req['password']
                })
                signup_requests.delete_one({'username': username})
                message = f"Approved user registration for {username}."
            elif action == 'reject':
                signup_requests.delete_one({'username': username})
                message = f"Rejected registration request for {username}."
    requests_list = list(signup_requests.find())
    return render_template('admin_requests.html', requests=requests_list, message=message)

@app.route('/admin/logs')
@login_required_admin
def admin_logs():
    filter_user = request.args.get('username', '').strip()
    filter_date = request.args.get('date', '').strip()
    query = {}
    if filter_user:
        query['username'] = filter_user
    if filter_date:
        query['date'] = filter_date

    log_list = list(profile_logs.find(query))
    total_scans = len(log_list)
    fake_scans = profile_logs.count_documents({**query, 'status': 'Fake Profile'})
    fake_percent = round((fake_scans / total_scans) * 100, 2) if total_scans > 0 else 0.0
    return render_template(
        'admin_logs.html',
        log_table=log_list,
        total_scans=total_scans,
        fake_percent=fake_percent,
        filter_user=filter_user,
        filter_date=filter_date
    )

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)
