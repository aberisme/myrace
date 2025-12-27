"""
    pip install flask
    pip install flask_sqlalchemy
    pip install pyserial
    pip install waitress

    python -m venv env
    
    ACTIVATE ENV
    env\\Scripts\\activate.bat
    source env/bin/activate

    
    pip freeze > requirements.txt
    pip install -r requirements.txt

"""

from flask import Flask, render_template, request, redirect, url_for, flash, make_response, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os

# download and upload csv
from werkzeug.utils import secure_filename
import csv
import io

from waitress import serve

#
import scan, serial
import threading

from zoneinfo import ZoneInfo
import pytz


app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///myrace.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Configuration CSV Upload
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'csv'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Create upload folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


db = SQLAlchemy(app)

def manila_now():
    """Return current time in Asia/Manila."""
    return datetime.now(ZoneInfo("Asia/Manila")).replace(tzinfo=None)
    #return datetime.strptime(datetime.now(ZoneInfo("Asia/Manila")).strftime("%Y-%m-%d %H:%M:%S"), "%Y-%m-%d %H:%M:%S")

# Model
class Participant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    # email = db.Column(db.String(120), nullable=False)
    bday = db.Column(db.Date, nullable=True)
    category = db.Column(db.String(50), nullable=True)
    number = db.Column(db.String(20), nullable=False, unique=True)
    gender = db.Column(db.String(5), nullable=True)
    sticker_id = db.Column(db.String(50), nullable=True, unique=True)
    race_id = db.Column(db.String(50), nullable=True)
    datetime = db.Column(db.DateTime, nullable=False, default=manila_now)

    def __repr__(self):
        return f'<Participant {self.name}>'

# Model
class Runner(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sticker_id = db.Column(db.String(50), nullable=True)
    number = db.Column(db.String(20), nullable=True)
    race_id = db.Column(db.String(50), nullable=True)
    race_tag = db.Column(db.String(50), nullable=True)
    is_read = db.Column(db.SmallInteger, nullable=True, default=0)
    is_dnf = db.Column(db.SmallInteger, nullable=True, default=0)
    is_bco = db.Column(db.SmallInteger, nullable=True, default=0)
    is_dns = db.Column(db.SmallInteger, nullable=True, default=0)
    start_time = db.Column(db.DateTime, nullable=True, default=None)
    finish_time = db.Column(db.String(50), nullable=True, default=None)
    datetime = db.Column(db.DateTime, nullable=False, default=manila_now)

    def __repr__(self):
        return f'<Runner {self.name}>'

# Model
class TRunner(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sticker_id = db.Column(db.String(50), nullable=True)
    number = db.Column(db.String(20), nullable=True)
    race_id = db.Column(db.String(50), nullable=True)
    race_tag = db.Column(db.String(50), nullable=True)
    is_read = db.Column(db.SmallInteger, nullable=True, default=0)
    is_dnf = db.Column(db.SmallInteger, nullable=True, default=0)
    is_bco = db.Column(db.SmallInteger, nullable=True, default=0)
    is_dns = db.Column(db.SmallInteger, nullable=True, default=0)
    start_time = db.Column(db.DateTime, nullable=True, default=None)
    finish_time = db.Column(db.String(50), nullable=True, default=None)
    datetime = db.Column(db.DateTime, nullable=False, default=manila_now)

    def __repr__(self):
        return f'<TRunner {self.name}>'

# Model
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=True)
    start_time = db.Column(db.DateTime, nullable=True, default=None)
    datetime = db.Column(db.DateTime, nullable=False, default=manila_now)

    def __repr__(self):
        return f'<Category {self.name}>'

# Routes
@app.route('/')
def index():
    participants = Participant.query.all()
    return render_template('index.html', participants=participants)

    
""" ------------------------------------------------------------------------------------ SCAN FOR REGISTRATION """
last_sticker_id = None

@app.route('/scanner')
def scanner():
    import read as rfid
    
    status = 0
    try:
        status, sticker_id = rfid.connect_reader()
    except Exception as e:
        status = -1
        print(f"An error occurred: {e}")
    
    if status == 1:
        result = {"status": "success", "sticker_id": sticker_id}
    elif status == -1:
        result = {"status": "unsuccessful", "sticker_id": "Reader not found"}
    else:
        result = {"status": "unsuccessful", "sticker_id": sticker_id}
    
    return jsonify(result)

""" ------------------------------------------------------------------------------------ START OF RACE API """

stop_event = threading.Event()

worker_thread = None  # keep track of the thread
process_thread = None
test_race = None
start_time = None

import queue
scan_queue = queue.Queue()

""" ------------------------------------------------------------------------------------ CATEGORY """
@app.route('/category_edit/<int:id>', methods=['GET', 'POST'])
def category_edit(id):
    
    if request.method == 'POST':
        id = request.form['id']

        start_time = None
        if request.form['start_time'] :
            dt = datetime.strptime(request.form['start_time'], "%Y-%m-%dT%H:%M")
            format_string = "%Y-%m-%d %H:%M:%S"
            start_time = datetime.strptime(str(dt), format_string)

        print(start_time)

        Category.query.filter_by(id=id).update({
            "category": request.form['category'],
            "start_time": start_time
        })

        try:
            db.session.commit()
            flash(f'Category updated successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating category!', 'error')
    
        return redirect('/category')

    category = Category.query.get_or_404(id)
    return render_template('category_edit.html', cat=category)

@app.route('/category_add', methods=['GET'])
def category_add():

    category = "5K"
    date_string = "2025-10-24 07:00:00"
    format_string = "%Y-%m-%d %H:%M:%S"

    start_time = datetime.strptime(date_string, format_string)

    category = Category(
        category=category,
        start_time=start_time,
        datetime=manila_now()
    )
       
    db.session.add(category)
    db.session.commit()

    result = {"status": "success", "message": f"Category added." }
            
    return jsonify(result)

    #return render_template('category.html')

@app.route('/category', methods=['GET'])
def category():
    category = Category.query.all()
    return render_template('category.html', category=category)

""" ------------------------------------------------------------------------------------ MANUAL """
@app.route('/manual', methods=['GET'])
def manual():
    return render_template('manual.html', test_race=test_race)
    

@app.route('/manual_add/<string:id>', methods=['GET', 'POST'])
def manual_add(id):
    global test_race, start_time, worker_thread
    
    print("MANUAL ADD -------------------")
    
    if worker_thread is not None:
        #print('start_time ------------------- ', start_time, type(start_time))
        #print('manila_now ------------------- ', manila_now(), type(manila_now()))
        
        #finish_time = manila_now() - start_time
        #finish_time = str(finish_time)
        #formatted = ':'.join(part.zfill(2) for part in finish_time.split(':'))
        
        #print('finish_time ------------------- ', formatted, type(formatted))
        try:    
            if test_race == 1:
                runner = Runner(
                    number=id,
                    race_tag='MANUAL',
                    #start_time=start_time,
                    #finish_time=finish_time,
                    datetime=manila_now()
                )
                   
                db.session.add(runner)
                db.session.commit()
            elif test_race == 0:
                runner = TRunner(
                    number=id,
                    race_tag='MANUAL',
                    #start_time=start_time,
                    #finish_time=finish_time,
                    datetime=manila_now()
                )
                   
                db.session.add(runner)
                db.session.commit()
                
            print("MANUAL ADD -----------runner number saved:", id)
            result = {"status": "success", "message": f"runner {id} added."}
            
            #insert_to_db(tag)
            #update_ui(tag)
            
        except Exception as e:
            db.session.rollback()
            print('Error in adding runner')
            #print(f"Error processing {id}: {e}")
            result = {"status": "error", "message": "Error while adding." }
        
    else :
        result = {"status": "error", "message": "No race yet." }
        
    return jsonify(result)

@app.route('/manual_adding/<string:id>', methods=['GET', 'POST'])
def manual_adding(id):
    
    date_string = "2025-10-23 07:00:00"
    format_string = "%Y-%m-%d %H:%M:%S"

    start_time = datetime.strptime(date_string, format_string)
    
    print("MANUAL ADDING -------------------")
    print('start_time ------------------- ', start_time, type(start_time))
    print('manila_now ------------------- ', manila_now(), type(manila_now()))
    
    finish_time = manila_now() - start_time
    finish_time = str(finish_time).split('.')[0]
    #formatted = ':'.join(part.zfill(2) for part in finish_time.split(':'))
    
    print('finish_time ------------------- ', finish_time, type(finish_time))
    try:    
        if True: #test_race == 1:
            runner = Runner(
                number=id,
                race_tag='MANUAL',
                #start_time=start_time,
                #finish_time=finish_time,
                datetime=manila_now()
            )
               
            db.session.add(runner)
            db.session.commit()
        elif test_race == 0:
            runner = TRunner(
                number=id,
                race_tag='MANUAL',
                #start_time=start_time,
                #finish_time=finish_time,
                datetime=manila_now()
            )
               
            db.session.add(runner)
            db.session.commit()
            
        print("MANUAL ADD -----------runner number saved:", id)
        result = {"status": "success", "message": f"runner {id} added."}
        
        #insert_to_db(tag)
        #update_ui(tag)
        
    except Exception as e:
        db.session.rollback()
        print('Error in adding runner')
        #print(f"Error processing {id}: {e}")
        result = {"status": "error", "message": "Error while adding." }
            
    return jsonify(result)


def get_finishers_data() :
    
    from sqlalchemy import func, desc, or_, and_

    # Get the minimum runner ID for each participant (first scan)
    first_scans = (
        db.session.query(
            Participant.id.label('participant_id'),
            func.min(Runner.id).label('first_runner_id')
        )
        .outerjoin(
            Runner,
            or_(
                and_(
                    Participant.sticker_id.isnot(None),
                    Runner.sticker_id.isnot(None),
                    Participant.sticker_id == Runner.sticker_id
                ),
                and_(
                    Participant.number.isnot(None),
                    Runner.number.isnot(None),
                    Participant.number == Runner.number
                )
            )
        )
        .group_by(Participant.id)
        .subquery()
    )

    # Main query
    results = (
        db.session.query(Participant, Runner, Category)
        .select_from(Participant)
        .outerjoin(first_scans, Participant.id == first_scans.c.participant_id)
        .outerjoin(Runner, Runner.id == first_scans.c.first_runner_id)
        .join(Category, Participant.category == Category.category)
        .filter(Runner.id.isnot(None))
        .order_by(desc(Runner.datetime))
        .all()
    )
    
    """
    # Get the minimum (first) datetime for each participant match
    first_scans = db.session.query(
        func.coalesce(Runner.sticker_id, Runner.number).label('identifier'),
        func.min(Runner.datetime).label('first_datetime')
    ).group_by(func.coalesce(Runner.sticker_id, Runner.number)).subquery()

    # Join participants with only their first runner scan
    results = db.session.query(Participant, Runner, Category).outerjoin(
        Runner,
        and_(
            or_(
                Participant.sticker_id == Runner.sticker_id,
                Participant.number == Runner.number
            )
        )
    ).outerjoin(
        first_scans,
        or_(
            Participant.sticker_id == first_scans.c.identifier,
            Participant.number == first_scans.c.identifier
        )
    ).join(
        Category,
        Participant.category == Category.category
    ).filter(
        #or_(
            Runner.datetime == first_scans.c.first_datetime #,
            #Runner.datetime.is_(None)
        #)
    ).order_by(desc(Runner.datetime)).all()
    """
    
    """
    for participant, runner in results:
        print(f"Participant: {participant.name}, Number: {participant.number}, Sticker: {participant.sticker_id}")
        if runner:
            print(f"  Runner Scan Time: {runner.datetime}")
        else:
            print("  No runner scan found")
    """

    data = []
    for participant, runner, category in results:
        data.append({
            "id": runner.id,
            "participant_name": participant.name,
            "gender": participant.gender,
            "category": participant.category,
            "sticker_id": participant.sticker_id,
            "runner_number": participant.number,
            "race_tag": runner.race_tag,
            "is_read": runner.is_read,
            "is_dnf": runner.is_dnf,
            "is_bco": runner.is_bco,
            "is_dns": runner.is_dns,
            "start_time": runner.start_time, #.strftime("%H:%M:%S (%Y-%m-%d)"),
            "finish_time": runner.finish_time,
            "runner_datetime": runner.datetime #.strftime("%H:%M:%S (%Y-%m-%d)")
        })
        
    return data

@app.route('/finisher/report')
def finisher_report():
    
    return render_template('finishers.html', finishers=get_finishers_data())
    

def get_finishers_data_all() :
    from sqlalchemy import func, desc, or_, and_
    
    # Get the minimum (first) datetime for each participant match
    first_scans = db.session.query(
        func.coalesce(Runner.sticker_id, Runner.number).label('identifier'),
        func.min(Runner.datetime).label('first_datetime')
    ).group_by(func.coalesce(Runner.sticker_id, Runner.number)).subquery()

    # Join participants with only their first runner scan
    results = db.session.query(Participant, Runner, Category).outerjoin(
        Runner,
        and_(
            or_(
                Participant.sticker_id == Runner.sticker_id,
                Participant.number == Runner.number
            )
        )
    ).outerjoin(
        first_scans,
        or_(
            Participant.sticker_id == first_scans.c.identifier,
            Participant.number == first_scans.c.identifier
        )
    ).join(
        Category,
        Participant.category == Category.category
    ).filter(
        #or_(
            Runner.datetime == first_scans.c.first_datetime #,
            #Runner.datetime.is_(None)
        #)
    ).order_by(desc(Runner.datetime)).all()
    
    """
    for participant, runner in results:
        print(f"Participant: {participant.name}, Number: {participant.number}, Sticker: {participant.sticker_id}")
        if runner:
            print(f"  Runner Scan Time: {runner.datetime}")
        else:
            print("  No runner scan found")
    """

    data = []
    for participant, runner, category in results:
        data.append({
            "id": runner.id,
            "participant_name": participant.name,
            "gender": participant.gender,
            "category": participant.category,
            "sticker_id": participant.sticker_id,
            "runner_number": participant.number,
            "race_tag": runner.race_tag,
            "is_read": runner.is_read,
            "is_dnf": runner.is_dnf,
            "is_bco": runner.is_bco,
            "is_dns": runner.is_dns,
            "start_time": runner.start_time, #.strftime("%H:%M:%S (%Y-%m-%d)"),
            "finish_time": runner.finish_time,
            "runner_datetime": runner.datetime #.strftime("%H:%M:%S (%Y-%m-%d)")
        })
        
    return data
    
@app.route('/finisher/report_all')
def finisher_report_all():
    return render_template('finishers_all.html', finishers=get_finishers_data_all())
    
@app.route('/race/<int:test>', methods=['GET'])
def race(test):
    global worker_thread, test_race, start_time
    race_status = False
    test_race = test #request.args.get('test', type=int)
    
    if worker_thread is not None:
        race_status = True
    print('test_race', test_race)

    category = Category.query.all()
    
    return render_template('race.html', race_status=race_status, test_race=test_race, start_time=start_time, category=category)
    
@app.route('/race_start', methods=['POST'])
def race_start():
    
    global start_time
    from dateutil import parser
    
    data = request.get_json()

    # start_time = parser.parse(data.get('start_time')) 
    # print('start_time ----------------', start_time)

    
    scan.connect_antenna()
    
    if scan.serial_status:
        global worker_thread, stop_event, scan_queue, test_race
        # Reset stop event each time you start
        stop_event.clear()

        def worker():
            while not stop_event.is_set():
                tag = scan.start_scan()  # runs until stopped
                scan_queue.put(tag)
                #print("---")

        worker_thread = threading.Thread(target=worker, daemon=True)
        worker_thread.start()
        
        def process_worker():
            with app.app_context():
                while True:
                    tag = scan_queue.get()   # blocks until a tag is available
                    
                    if tag is not None:
                        print("to be processed:", tag)
                        #st = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                        #print('start_time ------------------- ', start_time, type(start_time))
                        print('manila_now ------------------- ', manila_now(), type(manila_now()))
                        
                        #finish_time = manila_now() - start_time
                        #finish_time = str(finish_time)
                        #print('finish_time ------------------- ', finish_time, type(finish_time))

                        #formatted = ':'.join(part.zfill(2) for part in finish_time.split(':'))
                        # print('finish_time ------------------- ', formatted, type(formatted))
                        
                        try:
                            
                            if test_race == 1:
                                runner = Runner(
                                    sticker_id=tag,
                                    race_tag='RACE',
                                    #start_time=start_time,
                                    #finish_time=finish_time,
                                    datetime=manila_now()
                                )
                                   
                                db.session.add(runner)
                                db.session.commit()
                            elif test_race == 0 :
                                runner = TRunner(
                                    sticker_id=tag,
                                    race_tag='RACE',
                                    #start_time=start_time,
                                    #finish_time=finish_time,
                                    datetime=manila_now()
                                )
                                   
                                db.session.add(runner)
                                db.session.commit()
                                
                            print("tag saved:", tag)
                            #insert_to_db(tag)
                            #update_ui(tag)
                        except Exception as e:
                            db.session.rollback()
                            print('Error in adding runner')
                            
                            print(f"Error processing {tag}: {e}")
                            # optional: re-queue for retry
                            # scan_queue.put(tag)
                        finally:
                            scan_queue.task_done()
                    
        process_thread = threading.Thread(target=process_worker, daemon=True)
        process_thread.start()
        
        result = {"status": "success", "message": "Scanning started..." }
    
    else :
        scan.disconnect_antenna()
        result = {"status": "error", "message": "No serial available." }
        
    
    return jsonify(result)

@app.route('/race_stop', methods=['GET'])
def race_stop():
    global worker_thread, stop_event, process_thread, test_race
    
    stop_event.set()  # signal thread to stop
    
    test_race = None
    start_time = None
    
    if worker_thread:
        worker_thread.join(timeout=1)  # allow cleanup
        worker_thread = None
        
    if process_thread:
        process_thread.join(timeout=1)  # allow cleanup
        process_thread = None
        
        result = {"status": "success", "message" : "Scanning stopped..." }
    else:
        result = {"status": "success", "message" : "No theades to stop" }
    
    scan.disconnect_antenna()
    return jsonify(result)
    
""" ------------------------------------------------------------------------------------ END OF RACE API """

@app.route('/download/csv')
def download_csv():
    """Download data as CSV file"""
    data = Participant.query.all()
    
    # Create CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(['ID', 'Name', 'Birthdate', 'Category', 'Gender', 'Number', 'Sticker ID', 'Race ID', 'DateTime Added'])
    
    # Write data rows
    for item in data:
        writer.writerow([
            item.id,
            item.name,
            item.bday,
            item.category,
            item.gender,
            item.number,
            str(item.sticker_id),
            item.race_id,
            item.datetime.strftime('%Y-%m-%d %H:%M:%S')
        ])
    
    # Create response
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=participant_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return response

@app.route('/runner/test')
def runner_test():
    
    from sqlalchemy import union_all, desc, func
    
    results = (
        db.session.query(Participant, TRunner)
        .join(TRunner, (Participant.sticker_id == TRunner.sticker_id) | (Participant.number == TRunner.number) )
        .order_by(desc(TRunner.datetime))
        .all()
    )
    
    data = []
    for participant, runner in results:
        data.append({
            "id": getattr(runner, "id", None),
            "participant_name": getattr(participant, "name", None),
            "participant_sticker": getattr(participant, "sticker_id", None),
            "category": getattr(participant, "category", None),
            "gender": getattr(participant, "gender", None),
            "runner_number": getattr(participant, "number", None),
            "is_read": getattr(runner, "is_read", None),
            "is_dnf": getattr(runner, "is_dnf", None),
            "is_bco": getattr(runner, "is_bco", None),
            "is_dns": getattr(runner, "is_dns", None),
            "start_time": getattr(runner, "start_time", None).strftime("%H:%M:%S (%Y-%m-%d)") if getattr(runner, "start_time", None) else None,
            "finish_time": getattr(runner, "finish_time", None) if getattr(runner, "finish_time", None) else None,
            "runner_datetime": getattr(runner, "datetime", None).strftime("%H:%M:%S (%Y-%m-%d)") if getattr(runner, "datetime", None) else None
        })

    return jsonify(data)

@app.route('/truncate_runners', methods=['POST'])
def truncate_runners():
    data = request.get_json()
    confirm = data.get('confirm', False)
    
    if not confirm:
        return jsonify({
            "status": "error",
            "message": "Confirmation required to truncate table"
        }), 400
    
    try:
        if test_race == 0:
            num_deleted = db.session.query(TRunner).delete()
        else:
            num_deleted = db.session.query(Runner).delete()

        db.session.commit()
        
        return jsonify({
            "status": "success",
            "message": f"Truncated {num_deleted} records from Runner table"
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500
        

@app.route('/truncate_participants', methods=['POST'])
def truncate_participants():
    data = request.get_json()
    confirm = data.get('confirm', False)
    
    if not confirm:
        return jsonify({
            "status": "error",
            "message": "Confirmation required to truncate table"
        }), 400
    
    try:
        
        num_deleted = db.session.query(Participant).delete()
        db.session.commit()
        
        return jsonify({
            "status": "success",
            "message": f"Truncated {num_deleted} records from Participant table"
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500
        
      
      
@app.route('/runner/report')
def runner_report():
    
    #from sqlalchemy import union_all, desc, func
    
    """
    left = (
        db.session.query(Participant, Runner)
        .outerjoin(Runner, Participant.sticker_id == Runner.sticker_id)
    )

    right = (
        db.session.query(Participant, Runner)
        .outerjoin(Participant, Participant.number == Runner.number)
    )

    full_join = left.union_all(right)

    results = full_join.order_by(desc(Runner.datetime)).all()
    """
    
    """
    first_scans_subq = (
        db.session.query(
            Runner.sticker_id,
            Runner.number,
            func.min(Runner.datetime).label("first_scan_time")
        )
        .group_by(Runner.sticker_id)
        .subquery()
    )

    results = (
        db.session.query(Participant, Runner)
        .join(first_scans_subq, ((Participant.sticker_id == first_scans_subq.c.sticker_id) | (Participant.number == first_scans_subq.c.number) ))
        .join(
            Runner,
            ( (Runner.sticker_id == first_scans_subq.c.sticker_id) | (Runner.number == first_scans_subq.c.number) )
            &
            (Runner.datetime == first_scans_subq.c.first_scan_time)
        )
        .order_by(Runner.datetime.desc())
        .all()
    )
    """
    
    """
    # GET RACE and MANUAL tag
    from sqlalchemy import func, desc, or_, and_

    # Get the minimum (first) datetime for each participant match
    first_scans = db.session.query(
        func.coalesce(Runner.sticker_id, Runner.number).label('identifier'),
        func.min(Runner.datetime).label('first_datetime')
    ).group_by(func.coalesce(Runner.sticker_id, Runner.number)).subquery()

    # Join participants with only their first runner scan
    results = db.session.query(Participant, Runner, Category).outerjoin(
        Runner,
        and_(
            or_(
                Participant.sticker_id == Runner.sticker_id,
                Participant.number == Runner.number
            )
        )
    ).outerjoin(
        first_scans,
        or_(
            Participant.sticker_id == first_scans.c.identifier,
            Participant.number == first_scans.c.identifier
        )
    ).join(
        Category,
        Participant.category == Category.category
    ).filter(
        #or_(
            Runner.datetime == first_scans.c.first_datetime #,
            #Runner.datetime.is_(None)
        #)
    ).order_by(desc(Runner.datetime)).all()
    """
    
    from sqlalchemy import func, desc, or_, and_

    # Get the minimum runner ID for each participant (first scan)
    first_scans = (
        db.session.query(
            Participant.id.label('participant_id'),
            func.min(Runner.id).label('first_runner_id')
        )
        .outerjoin(
            Runner,
            or_(
                and_(
                    Participant.sticker_id.isnot(None),
                    Runner.sticker_id.isnot(None),
                    Participant.sticker_id == Runner.sticker_id
                ),
                and_(
                    Participant.number.isnot(None),
                    Runner.number.isnot(None),
                    Participant.number == Runner.number
                )
            )
        )
        .group_by(Participant.id)
        .subquery()
    )

    # Main query
    results = (
        db.session.query(Participant, Runner, Category)
        .select_from(Participant)
        .outerjoin(first_scans, Participant.id == first_scans.c.participant_id)
        .outerjoin(Runner, Runner.id == first_scans.c.first_runner_id)
        .join(Category, Participant.category == Category.category)
        .filter(Runner.id.isnot(None))
        .order_by(desc(Runner.datetime))
        .all()
    )
    
    
    
    
    """
    for participant, runner in results:
        print(f"Participant: {participant.name}, Number: {participant.number}, Sticker: {participant.sticker_id}")
        if runner:
            print(f"  Runner Scan Time: {runner.datetime}")
        else:
            print("  No runner scan found")
    """
    
    
    data = []
    for participant, runner, category in results:
        
        print("P cat", participant.category)
        print("C cat", category.start_time)

        if runner.start_time is None:
            start_time = category.start_time
            finish_time = runner.datetime - category.start_time
            finish_time = str(finish_time).split('.')[0]

            print(finish_time, runner.id)
            print(type(category.start_time))
            print(type(finish_time))

            # update runner start_time and finish_time
            Runner.query.filter_by(id=runner.id).update({
                "start_time": start_time,
                "finish_time": finish_time
            })
            db.session.commit()
        
        else:
            start_time = runner.start_time
            finish_time = runner.finish_time

        data.append({
            "id": runner.id,
            "participant_name": participant.name,
            "participant_sticker": participant.sticker_id,
            "category": participant.category,
            "gender": participant.gender,
            "runner_number": participant.number,
            "race_tag" : runner.race_tag,
            "is_read": runner.is_read,
            "is_dnf": runner.is_dnf,
            "is_bco": runner.is_bco,
            "is_dns": runner.is_dns,
            "start_time": start_time.strftime("%H:%M:%S (%Y-%m-%d)"), #runner.start_time.strftime("%H:%M:%S (%Y-%m-%d)"),
            "finish_time": finish_time,
            "runner_datetime": runner.datetime.strftime("%H:%M:%S (%Y-%m-%d)")
        })

    return jsonify(data)
    


""" -------------------------------------------------------------------------- MARKINGS """
@app.route('/finishers/<int:id>/mark-read', methods=['POST'])
def mark_read(id):
    """Mark a finisher as read"""
    if test_race == 0:
        runner = TRunner.query.get_or_404(id)
        runner.is_read = 1
        db.session.commit()

    else :
        runner = Runner.query.get_or_404(id)
        runner.is_read = 1
        db.session.commit()
    
    return jsonify({'status': 1, 'finisher': id})

@app.route('/finishers/<int:id>/mark-dnf', methods=['POST'])
def mark_dnf(id):
    """Mark a finisher as DNf"""
    if test_race == 0:
        runner = TRunner.query.get_or_404(id)
        runner.is_dnf = 1
        db.session.commit()

    else :
        runner = Runner.query.get_or_404(id)
        runner.is_dnf = 1
        db.session.commit()
    
    return jsonify({'status': 1, 'finisher': id})

@app.route('/finishers/<int:id>/mark-bco', methods=['POST'])
def mark_bco(id):
    """Mark a finisher as BCO"""
    if test_race == 0:
        runner = TRunner.query.get_or_404(id)
        runner.is_bco = 1
        db.session.commit()

    else :
        runner = Runner.query.get_or_404(id)
        runner.is_bco = 1
        db.session.commit()
    
    return jsonify({'status': 1, 'finisher': id})
    
@app.route('/finishers/<int:id>/mark-dns', methods=['POST'])
def mark_dns(id):
    """Mark a finisher as DNS"""
    if test_race == 0:
        runner = TRunner.query.get_or_404(id)
        runner.is_dns = 1
        db.session.commit()

    else :
        runner = Runner.query.get_or_404(id)
        runner.is_dns = 1
        db.session.commit()
    
    return jsonify({'status': 1, 'finisher': id})

@app.route('/finishers')
def get_finishers():
    
    from sqlalchemy import func, desc, or_, and_

    # Get the minimum runner ID for each participant (first scan)
    first_scans = (
        db.session.query(
            Participant.id.label('participant_id'),
            func.min(Runner.id).label('first_runner_id')
        )
        .outerjoin(
            Runner,
            or_(
                and_(
                    Participant.sticker_id.isnot(None),
                    Runner.sticker_id.isnot(None),
                    Participant.sticker_id == Runner.sticker_id
                ),
                and_(
                    Participant.number.isnot(None),
                    Runner.number.isnot(None),
                    Participant.number == Runner.number
                )
            )
        )
        .group_by(Participant.id)
        .subquery()
    )

    # Main query
    results = (
        db.session.query(Participant, Runner, Category)
        .select_from(Participant)
        .outerjoin(first_scans, Participant.id == first_scans.c.participant_id)
        .outerjoin(Runner, Runner.id == first_scans.c.first_runner_id)
        .join(Category, Participant.category == Category.category)
        .filter(Runner.id.isnot(None))
        .order_by(desc(Runner.datetime))
        .all()
    )
    
    """
    from sqlalchemy import func, desc, or_, and_

    # Get the minimum (first) datetime for each participant match
    first_scans = db.session.query(
        func.coalesce(Runner.sticker_id, Runner.number).label('identifier'),
        func.min(Runner.datetime).label('first_datetime')
    ).group_by(func.coalesce(Runner.sticker_id, Runner.number)).subquery()

    # Join participants with only their first runner scan
    results = db.session.query(Participant, Runner, Category).outerjoin(
        Runner,
        and_(
            or_(
                Participant.sticker_id == Runner.sticker_id,
                Participant.number == Runner.number
            )
        )
    ).outerjoin(
        first_scans,
        or_(
            Participant.sticker_id == first_scans.c.identifier,
            Participant.number == first_scans.c.identifier
        )
    ).join(
        Category,
        Participant.category == Category.category
    ).filter(
        #or_(
            Runner.datetime == first_scans.c.first_datetime #,
            #Runner.datetime.is_(None)
        #)
    ).order_by(desc(Runner.datetime)).all() 
    """
    
    
    """
    for participant, runner in results:
        print(f"Participant: {participant.name}, Number: {participant.number}, Sticker: {participant.sticker_id}")
        if runner:
            print(f"  Runner Scan Time: {runner.datetime}")
        else:
            print("  No runner scan found")
    """

    data = []
    for participant, runner, category in results:
        data.append({
            "id": runner.id,
            "participant_name": participant.name,
            # "email": participant.email,
            "birthdate": participant.bday,
            "category": participant.category,
            "gender": participant.gender,
            "runner_number": participant.number,
            "sticker_id": str(participant.sticker_id),
            "race_id" : participant.race_id,
            "race_tag": runner.race_tag,
            "is_read": runner.is_read,
            "is_dnf": runner.is_dnf,
            "is_bco": runner.is_bco,
            "is_dns": runner.is_dns,
            "start_time": runner.start_time.strftime("%H:%M:%S (%Y-%m-%d)"),
            "finish_time": runner.finish_time,
            "time_scanned": runner.datetime.strftime("%H:%M:%S (%Y-%m-%d)")
        })

    # Create CSV in memory
    output = io.StringIO()
    
    fieldnames = ["id", "participant_name", "birthdate", "category", "gender", "runner_number", "sticker_id", "race_id",
                    "race_tag", "is_read", "is_dnf", "is_bco", "is_dns", "start_time", "finish_time", "time_scanned"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(data)
    
    # Create response
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=finisher_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return response
    

@app.route('/finishers_all')
def get_finishers_all():

    from sqlalchemy import func, desc, or_, and_

    # Get the minimum (first) datetime for each participant match
    first_scans = db.session.query(
        func.coalesce(Runner.sticker_id, Runner.number).label('identifier'),
        func.min(Runner.datetime).label('first_datetime')
    ).group_by(func.coalesce(Runner.sticker_id, Runner.number)).subquery()

    # Join participants with only their first runner scan
    results = db.session.query(Participant, Runner, Category).outerjoin(
        Runner,
        and_(
            or_(
                Participant.sticker_id == Runner.sticker_id,
                Participant.number == Runner.number
            )
        )
    ).outerjoin(
        first_scans,
        or_(
            Participant.sticker_id == first_scans.c.identifier,
            Participant.number == first_scans.c.identifier
        )
    ).join(
        Category,
        Participant.category == Category.category
    ).filter(
        #or_(
            Runner.datetime == first_scans.c.first_datetime #,
            #Runner.datetime.is_(None)
        #)
    ).order_by(desc(Runner.datetime)).all() 
    
    """
    for participant, runner in results:
        print(f"Participant: {participant.name}, Number: {participant.number}, Sticker: {participant.sticker_id}")
        if runner:
            print(f"  Runner Scan Time: {runner.datetime}")
        else:
            print("  No runner scan found")
    """

    data = []
    for participant, runner, category in results:
        data.append({
            "id": runner.id,
            "participant_name": participant.name,
            # "email": participant.email,
            "birthdate": participant.bday,
            "category": participant.category,
            "gender": participant.gender,
            "runner_number": participant.number,
            "sticker_id": str(participant.sticker_id),
            "race_id" : participant.race_id,
            "race_tag": runner.race_tag,
            "is_read": runner.is_read,
            "is_dnf": runner.is_dnf,
            "is_bco": runner.is_bco,
            "is_dns": runner.is_dns,
            "start_time": runner.start_time.strftime("%H:%M:%S (%Y-%m-%d)"),
            "finish_time": runner.finish_time,
            "time_scanned": runner.datetime.strftime("%H:%M:%S (%Y-%m-%d)")
        })

    # Create CSV in memory
    output = io.StringIO()
    
    fieldnames = ["id", "participant_name", "birthdate", "category", "gender", "runner_number", "sticker_id", "race_id",
                    "race_tag", "is_read", "is_dnf", "is_bco", "is_dns", "start_time", "finish_time", "time_scanned"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(data)
    
    # Create response
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=finisher_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return response
    

    
@app.route('/test/results')
def get_test_results():
    from sqlalchemy import union_all, desc, func
    """ ------------------------------------------------------------------ Download data as CSV file"""
    
    results = (
        db.session.query(Participant, TRunner)
        .join(TRunner, (Participant.sticker_id == TRunner.sticker_id) | (Participant.number == TRunner.number) )
        .order_by(desc(TRunner.datetime))
        .all()
    )
    
    data = []
    for participant, runner in results:
        data.append({
            "participant_name": getattr(participant, "name", None),
            # "email": getattr(participant, "email", None),
            "birthdate": getattr(participant, "birthdate", None),
            "category": getattr(participant, "category", None),
            "gender": getattr(participant, "gender", None),
            "runner_number": getattr(participant, "number", None),
            "sticker_id": getattr(runner, "sticker_id", None),
            "race_id": getattr(runner, "race_id", None),
            "race_tag": getattr(runner, "race_tag", None),
            "is_read": getattr(runner, "is_read", None),
            "is_dnf": getattr(runner, "is_dnf", None),
            "is_bco": getattr(runner, "is_bco", None),
            "is_dns": getattr(runner, "is_dns", None),
            "start_time": getattr(runner, "start_time", None).strftime("%H:%M:%S (%Y-%m-%d)") if getattr(runner, "start_time", None) else None,
            "finish_time": getattr(runner, "finish_time", None),
            "time_scanned": getattr(runner, "datetime", None).strftime("%H:%M:%S (%Y-%m-%d)") if getattr(runner, "datetime", None) else None
        })

    
    # Create CSV in memory
    output = io.StringIO()
    
    fieldnames = ["participant_name", "birthdate", "category", "gender", "runner_number", "sticker_id", "race_id", "race_tag",
                    "is_read", "is_dnf", "is_bco", "is_dns", "start_time", "finish_time", "time_scanned"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(data)
    
    # Create response
    output.seek(0)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=test_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    
    return response


@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        name = request.form['name']
        # email = request.form['email']
        birthdate = request.form.get('bday') or None
        category = request.form['category']
        gender = request.form.get('gender') or None
        number = request.form['number']
        sticker_id = request.form.get('sticker_id') or None
        race_id = request.form.get('race_id') or None
        
        # Parse datetime if provided, otherwise use current time
        datetime_str = request.form['datetime']
        if datetime_str:
            try:
                dt = datetime.fromisoformat(datetime_str.replace('T', ' '))
            except:
                dt = datetime.utcnow()
                # dt = manila_now()
        else:
            dt = manila_now()
        
        participant = Participant(
            name=name,
            # email=email,
            bday = (datetime.strptime(birthdate, "%Y-%m-%d").date()
                    if request.form.get('bday')
                    else None
            ),
            category = category,
            number=number,
            gender=gender,
            sticker_id=sticker_id,
            race_id=race_id,
            datetime=dt
        )

        # print(birthday)
        
        try:
            db.session.add(participant)
            db.session.commit()
            flash('Participant created successfully!', 'success')
            return redirect(url_for('index'))
        except Exception as e:
            db.session.rollback()
            if "UNIQUE constraint failed" in str(e.orig) or "duplicate key value" in str(e.orig):
                flash('Sticker ID already assigned to a runner!', 'error')
            else:
                flash('Error creating participant!', 'error')
    
    return render_template('create.html')


@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit(id):
    participant = Participant.query.get_or_404(id)
    from sqlalchemy.exc import IntegrityError
    
    if request.method == 'POST':
        participant.name = request.form['name']
        #participant.email = request.form['email']
        participant.birthdate = request.form['bday']
        participant.category = request.form['category']
        participant.gender = request.form.get('gender') or None
        participant.number = request.form['number']
        participant.sticker_id = request.form.get('sticker_id') or None
        participant.race_id = request.form['race_id']
        
        # Parse datetime if provided
        datetime_str = request.form['datetime']
        if datetime_str:
            try:
                participant.datetime = manila_now() #datetime.fromisoformat(datetime_str.replace('T', ' '))
            except:
                pass
        
        try:
            db.session.commit()
            flash('Participant updated successfully!', 'success')
            return redirect(url_for('index'))
        except IntegrityError as e:
            db.session.rollback()
            if "sticker_id" in str(e.orig):  # check if the error is from sticker_id column
                flash('Error: Sticker ID already exists!', 'error')
            else:
                flash('Database integrity error!', 'error')
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating participant! {str(e)}', 'error')
    
    return render_template('edit.html', participant=participant)

@app.route('/edit_time/<int:id>', methods=['GET', 'POST'])
def edit_time(id):
    
    if request.method == 'POST':
        id = request.form['id']
        
        runner = Runner.query.get_or_404(id)
        runner.finish_time = request.form['timeInput']
        name = request.form['name']
        try:
            db.session.commit()
            flash(f'{name} Finish Time updated successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating finish time of {name}!', 'error')
    
        return redirect('/finisher/report')
    
    from sqlalchemy import or_, and_

    # Get runner with matching participant
    result = db.session.query(
        Runner,
        Participant
    ).outerjoin(
        Participant,
        or_(
            Runner.sticker_id == Participant.sticker_id,
            Runner.number == Participant.number
        )
    ).filter(
        and_(Runner.id == id)
    ).first()

    if result:
        runner, participant = result
        return render_template('edit_time.html', participant=participant, runner=runner)
        
        return jsonify({
            'runner': {
                'id': runner.id,
                'runner_number': runner.number,
                'sticker_id': runner.sticker_id,
                'finish_time': runner.finish_time
            },
            'participant': {
                'id': participant.id,
                'name': participant.name,
                'email': participant.email,
                'number': participant.number,
                'sticker_id': participant.sticker_id
            } if participant else None
        })


@app.route('/delete/<int:id>')
def delete(id):
    participant = Participant.query.get_or_404(id)
    
    try:
        db.session.delete(participant)
        db.session.commit()
        flash('Participant deleted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash('Error deleting participant!', 'error')
    
    return redirect(url_for('index'))
    
@app.route('/delete_run/<int:id>')
def delete_run(id):
    runner = Runner.query.get_or_404(id)
    
    try:
        db.session.delete(runner)
        db.session.commit()
        flash('Run deleted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash('Error deleting run!', 'error')
    
    return redirect(url_for('finisher_report_all'))

@app.route('/view/<int:id>')
def view(id):
    participant = Participant.query.get_or_404(id)
    return render_template('view.html', participant=participant)

""" -------------------------------------------------------------------------- SCAN SEARCH """
@app.route('/scan/search')
def scan_search():
    
    return render_template('search.html')


@app.route('/search_sticker', methods=['POST'])
def search_sticker():
    try:
        sticker_id = request.json.get('sticker_id')
        
        # Query your database for participant data
        # Adjust this query based on your database model
        participant = Participant.query.filter_by(sticker_id=sticker_id).first()
        
        if participant:
            return jsonify({
                'success': True,
                'data': {
                    'id': participant.id,
                    'name': participant.name,
                    'bday': participant.bday.strftime("%Y-%m-%d") if participant.bday else None,
                    'gender': participant.gender,
                    'category': participant.category,
                    'number': participant.number,
                    'sticker_id': participant.sticker_id,
                    # Add other fields as needed
                }
            })
        else:
            return jsonify({
                'success': False,
                'message': 'No participant found with this sticker ID'
            })
    
    except Exception as e:
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500
        
        
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    
@app.route('/import-participants', methods=['GET', 'POST'])
def import_participants():
    if request.method == 'POST':
        # Check if file is in request
        if 'file' not in request.files:
            return jsonify({'error': 'No file part'}), 400
        
        file = request.files['file']
        
        # Check if file is selected
        if file.filename == '':
            return jsonify({'error': 'No selected file'}), 400
        
        # Check if file is CSV
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Process CSV
            imported_count = 0
            skipped_count = 0
            errors = []
            
            try:
                with open(filepath, 'r', encoding='utf-8') as csvfile:
                    csv_reader = csv.DictReader(csvfile)
                    
                    for row_num, row in enumerate(csv_reader, start=2):  # start=2 because row 1 is header
                        try:
                            error = False
                            # Check if email already exists
                            
                            """
                            existing = Participant.query.filter_by(email=row['email']).first()
                            if existing:
                                skipped_count += 1
                                errors.append(f"Row {row_num}: Duplicate email '{row['email']}'")
                                error = True
                            """

                            # Check if number already exists
                            existing = Participant.query.filter_by(number=row['number']).first()
                            if existing:
                                skipped_count += 1
                                errors.append(f"Row {row_num}: Duplicate number '{row['number']}'")
                                error = True
                                
                            if error:
                                continue
                            
                            # Create new participant
                            participant = Participant(
                                name=row['name'],
                                # email=row['email'],
                                # bday=datetime.strptime(row['birthdate'], "%m/%d/%Y").date() or None,
                                
                                bday = (
                                    datetime.strptime(row['birthdate'], "%m/%d/%Y").date()
                                    if row.get('birthdate')
                                    else None
                                ),

                                category=row['category'],
                                gender=row['gender'],
                                number=row['number'],
                                
                                sticker_id = (
                                    str(row['sticker_id'])
                                    if row.get('sticker_id')
                                    else None
                                ),
                                
                                race_id=row['race_id'],
                                datetime=manila_now()  # Uses default or specify from CSV if available
                            )
                            
                            db.session.add(participant)
                            imported_count += 1
                            
                        except KeyError as e:
                            errors.append(f"Row {row_num}: Missing column {str(e)}")
                            skipped_count += 1
                        except Exception as e:
                            errors.append(f"Row {row_num}: {str(e)}")
                            skipped_count += 1
                    
                    # Commit all changes
                    db.session.commit()
                
                # Clean up uploaded file
                os.remove(filepath)
                
                return jsonify({
                    'success': True,
                    'imported': imported_count,
                    'skipped': skipped_count,
                    'errors': errors
                }), 200
                
            except Exception as e:
                db.session.rollback()
                if os.path.exists(filepath):
                    os.remove(filepath)
                return jsonify({'error': f'Error processing CSV: {str(e)}'}), 500
        
        else:
            return jsonify({'error': 'Invalid file type. Please upload a CSV file.'}), 400
    
    return render_template('upload.html')
    # GET request - return HTML form
    return '''
    <!doctype html>
    <html>
    <head>
        <title>Import Participants</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px; }
            .container { border: 1px solid #ddd; border-radius: 8px; padding: 30px; }
            h2 { color: #333; }
            input[type="file"] { margin: 20px 0; }
            button { background-color: #4CAF50; color: white; padding: 10px 20px; 
                     border: none; border-radius: 4px; cursor: pointer; font-size: 16px; }
            button:hover { background-color: #45a049; }
            .info { background-color: #e7f3fe; border-left: 4px solid #2196F3; 
                    padding: 12px; margin: 20px 0; }
            #result { margin-top: 20px; padding: 15px; border-radius: 4px; display: none; }
            .success { background-color: #d4edda; border: 1px solid #c3e6cb; color: #155724; }
            .error { background-color: #f8d7da; border: 1px solid #f5c6cb; color: #721c24; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>Import Participants from CSV</h2>
            <div class="info">
                <strong>CSV Format Required:</strong><br>
                Columns: name, email, number, sticker_id, race_id<br>
                Example: John Doe,john@email.com,09171234567,STICKER001,RACE123
            </div>
            <form id="uploadForm" enctype="multipart/form-data">
                <input type="file" name="file" accept=".csv" required>
                <br>
                <button type="submit">Upload and Import</button>
            </form>
            <div id="result"></div>
        </div>
        
        <script>
            document.getElementById('uploadForm').addEventListener('submit', async (e) => {
                e.preventDefault();
                
                const formData = new FormData(e.target);
                const resultDiv = document.getElementById('result');
                
                try {
                    const response = await fetch('/import-participants', {
                        method: 'POST',
                        body: formData
                    });
                    
                    const data = await response.json();
                    
                    if (data.success) {
                        resultDiv.className = 'success';
                        resultDiv.innerHTML = `
                            <strong>Import Successful!</strong><br>
                            Imported: ${data.imported} participants<br>
                            Skipped: ${data.skipped} participants<br>
                            ${data.errors.length > 0 ? '<br><strong>Errors:</strong><br>' + data.errors.join('<br>') : ''}
                        `;
                    } else {
                        resultDiv.className = 'error';
                        resultDiv.innerHTML = `<strong>Error:</strong> ${data.error}`;
                    }
                    
                    resultDiv.style.display = 'block';
                    e.target.reset();
                    
                } catch (error) {
                    resultDiv.className = 'error';
                    resultDiv.innerHTML = `<strong>Error:</strong> ${error.message}`;
                    resultDiv.style.display = 'block';
                }
            });
        </script>
    </body>
    </html>
    '''
    

# Create templates directory and HTML templates
def create_templates():
    templates_dir = 'templates'
    if not os.path.exists(templates_dir):
        os.makedirs(templates_dir)
    
    # Base template
    base_template = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Flask CRUD App{% endblock %}</title>
    <!--
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    -->
    <link href="{{ url_for('static', filename='css/bootstrap.min.css') }}" rel="stylesheet">
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
        <div class="container">
            <a class="navbar-brand" href="{{ url_for('index') }}">Participant Manager</a>
            <div class="navbar-nav">
                <a class="nav-link" href="{{ url_for('index') }}">Home</a>
                <a class="nav-link" href="{{ url_for('download_csv') }}">Download</a>
            </div>
        </div>
    </nav>

    <div class="container mt-4">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
                {% for category, message in messages %}
                    <div class="alert alert-{{ 'danger' if category == 'error' else 'success' }} alert-dismissible fade show" role="alert">
                        {{ message }}
                        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                    </div>
                {% endfor %}
            {% endif %}
        {% endwith %}

        {% block content %}{% endblock %}
    </div>

    <!--
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    -->
    <script src="{{ url_for('static', filename='js/bootstrap.bundle.min.js') }}"></script>
</body>
</html>'''
    
    # Index template
    index_template = '''{% extends "base.html" %}

{% block title %}Participants - Flask CRUD App{% endblock %}

{% block content %}
<div class="d-flex justify-content-between align-items-center mb-4">
    <h2>Participants</h2>
    <a href="{{ url_for('create') }}" class="btn btn-primary">Add New Participant</a>
</div>

{% if participants %}
<div class="table-responsive">
    <table class="table table-striped table-hover">
        <thead class="table-dark">
            <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Number</th>
                <th>Sticker ID</th>
                <th>Race ID</th>
                <th>DateTime</th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            {% for participant in participants %}
            <tr>
                <td>{{ participant.id }}</td>
                <td>{{ participant.name }}</td>
                <td>{{ participant.email }}</td>
                <td>{{ participant.number }}</td>
                <td>{{ participant.sticker_id }}</td>
                <td>{{ participant.race_id }}</td>
                <td>{{ participant.datetime.strftime('%Y-%m-%d %H:%M:%S') }}</td>
                <td>
                    <a href="{{ url_for('view', id=participant.id) }}" class="btn btn-sm btn-info">View</a>
                    <a href="{{ url_for('edit', id=participant.id) }}" class="btn btn-sm btn-warning">Edit</a>
                    <a href="{{ url_for('delete', id=participant.id) }}" class="btn btn-sm btn-danger" 
                       onclick="return confirm('Are you sure you want to delete this participant?')">Delete</a>
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% else %}
<div class="alert alert-info">
    No participants found. <a href="{{ url_for('create') }}">Add the first one!</a>
</div>
{% endif %}
{% endblock %}'''
    
    # Create template
    create_template = '''{% extends "base.html" %}

{% block title %}Add Participant - Flask CRUD App{% endblock %}

{% block content %}
<h2>Add New Participant</h2>

<form method="POST" class="row g-3">
    <div class="col-md-6">
        <label for="name" class="form-label">Name</label>
        <input type="text" class="form-control" id="name" name="name" required>
    </div>
    <div class="col-md-6">
        <label for="email" class="form-label">Email</label>
        <input type="email" class="form-control" id="email" name="email" required>
    </div>
    <div class="col-md-6">
        <label for="number" class="form-label">Number</label>
        <input type="text" class="form-control" id="number" name="number" required>
    </div>
    <div class="col-md-6">
        <label for="sticker_id" class="form-label">Sticker ID</label>
        <div class="input-group">
            <input type="text" class="form-control" id="sticker_id" name="sticker_id" required>
            <button type="button" class="btn btn-outline-secondary" id="scanBtn">
                <i class="fas fa-wifi"></i> Scan
            </button>
            </div>
    </div>
    <div class="col-md-6">
        <label for="race_id" class="form-label">Race ID</label>
        <input type="text" class="form-control" id="race_id" name="race_id" required>
    </div>
    <div class="col-md-6">
        <label for="datetime" class="form-label">Date Time</label>
        <input type="datetime-local" class="form-control" id="datetime" name="datetime">
        <div class="form-text">Leave empty to use current time</div>
    </div>
    <div class="col-12">
        <button type="submit" class="btn btn-primary">Create Participant</button>
        <a href="{{ url_for('index') }}" class="btn btn-secondary">Cancel</a>
    </div>
</form>
{% endblock %}'''
    
    # Edit template
    edit_template = '''{% extends "base.html" %}

{% block title %}Edit Participant - Flask CRUD App{% endblock %}

{% block content %}
<h2>Edit Participant</h2>

<form method="POST" class="row g-3">
    <div class="col-md-6">
        <label for="name" class="form-label">Name</label>
        <input type="text" class="form-control" id="name" name="name" value="{{ participant.name }}" required>
    </div>
    <div class="col-md-6">
        <label for="email" class="form-label">Email</label>
        <input type="email" class="form-control" id="email" name="email" value="{{ participant.email }}" required>
    </div>
    <div class="col-md-6">
        <label for="number" class="form-label">Number</label>
        <input type="text" class="form-control" id="number" name="number" value="{{ participant.number }}" required>
    </div>
    <div class="col-md-6">
        <label for="sticker_id" class="form-label">Sticker ID</label>
        <input type="text" class="form-control" id="sticker_id" name="sticker_id" value="{{ participant.sticker_id }}" required>
    </div>
    <div class="col-md-6">
        <label for="race_id" class="form-label">Race ID</label>
        <input type="text" class="form-control" id="race_id" name="race_id" value="{{ participant.race_id }}" required>
    </div>
    <div class="col-md-6">
        <label for="datetime" class="form-label">Date Time</label>
        <input type="datetime-local" class="form-control" id="datetime" name="datetime" 
               value="{{ participant.datetime.strftime('%Y-%m-%dT%H:%M') }}">
    </div>
    <div class="col-12">
        <button type="submit" class="btn btn-primary">Update Participant</button>
        <a href="{{ url_for('index') }}" class="btn btn-secondary">Cancel</a>
    </div>
</form>
{% endblock %}'''
    
    # View template
    view_template = '''{% extends "base.html" %}

{% block title %}View Participant - Flask CRUD App{% endblock %}

{% block content %}
<div class="d-flex justify-content-between align-items-center mb-4">
    <h2>Participant Details</h2>
    <div>
        <a href="{{ url_for('edit', id=participant.id) }}" class="btn btn-warning">Edit</a>
        <a href="{{ url_for('index') }}" class="btn btn-secondary">Back to List</a>
    </div>
</div>

<div class="card">
    <div class="card-body">
        <div class="row">
            <div class="col-md-6">
                <p><strong>ID:</strong> {{ participant.id }}</p>
                <p><strong>Name:</strong> {{ participant.name }}</p>
                <p><strong>Email:</strong> {{ participant.email }}</p>
                <p><strong>Number:</strong> {{ participant.number }}</p>
            </div>
            <div class="col-md-6">
                <p><strong>Sticker ID:</strong> {{ participant.sticker_id }}</p>
                <p><strong>Race ID:</strong> {{ participant.race_id }}</p>
                <p><strong>Date Time:</strong> {{ participant.datetime.strftime('%Y-%m-%d %H:%M:%S') }}</p>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''
    
    # Write all templates
    """
    with open(f'{templates_dir}/base.html', 'w') as f:
        f.write(base_template)
    with open(f'{templates_dir}/index.html', 'w') as f:
        f.write(index_template)
    with open(f'{templates_dir}/create.html', 'w') as f:
        f.write(create_template)
    with open(f'{templates_dir}/edit.html', 'w') as f:
        f.write(edit_template)
    with open(f'{templates_dir}/view.html', 'w') as f:
        f.write(view_template)
    """

if __name__ == '__main__':
    # Create templates
    # create_templates()
    
    # Create database tables
    with app.app_context():
        db.create_all()
    
    # Run the app
    # app.run(debug=True)
    app.run(host='0.0.0.0', port=5000, debug=True)

    # host = "0.0.0.0"
    # port = 8000
    # print("server running ... port 8000")
    # serve(app, host=host, port=port)
