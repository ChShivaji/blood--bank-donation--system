from flask import Flask, render_template, request, redirect, session, flash
import sqlite3
import sqlite3
from flask_mail import Mail, Message
import pgeocode
import math

app = Flask(__name__)
app.secret_key = "bloodbanksecret2024" # Upgraded secret key

# Email configuration
app.config['MAIL_SERVER']='smtp.gmail.com'
app.config['MAIL_PORT']=587
app.config['MAIL_USE_TLS']=True
# --- IMPORTANT: EMAIL CREDENTIALS ---
app.config['MAIL_USERNAME']='shivajicheduruvelliugraiah@gmail.com'
app.config['MAIL_PASSWORD']='yiuhwqnvzfjxfrwo'

mail = Mail(app)

def get_db():
    conn = sqlite3.connect("bloodbank.db")
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/")
def home():
    return render_template("home.html")

@app.route("/donor",methods=["GET","POST"])
def donor():
    if request.method=="POST":

        name=request.form["name"]
        phone=request.form["phone"]
        age=request.form["age"]
        city=request.form["city"]
        address=request.form.get("address", "N/A")
        pincode=request.form.get("pincode", 0)
        blood=request.form["blood"]
        date=request.form["date"]

        db=get_db()
        db.execute("INSERT INTO donors(name,phone,age,city,address,pincode,blood_group,last_donation) VALUES(?,?,?,?,?,?,?,?)",
                   (name,phone,age,city,address,pincode,blood,date))
        db.commit()

        # Added Flash specific to Donor Registration
        flash(f"Thank you, {name}! You have been successfully registered as a donor.", "success")
        
        # PROACTIVE FEATURE: Immediately notify pending requesters about this new donor
        matching_requests = db.execute("SELECT * FROM requests WHERE blood_group=?", (blood,)).fetchall()
        
        if matching_requests:
            emails_sent = 0
            for r in matching_requests:
                if r["email"]:
                    msg = Message(
                        f"URGENT: New {blood} Donor Registered",
                        sender=app.config.get('MAIL_USERNAME', "noreply@bloodbank.com"),
                        recipients=[r["email"]]
                    )
                    
                    msg.body = f"""
Dear {r["name"]},

Great news! A new {blood} donor has just registered on the Blood Bank platform.

Donor Details:
Name: {name}
Age: {age}
Blood Group: {blood}
Phone: {phone}
Location: {city} - {pincode}
Address: {address}
Last Donation Date: {date or 'Never'}

Please contact them immediately if you still require assistance.

Stay Safe,
Blood Bank Management System
                    """
                    print(f"\\n--- AUTOMATED EMAIL TO {r['email']} ---")
                    print(msg.body)
                    print("---------------------------------------\\n")
                    try:
                        mail.send(msg)
                        emails_sent += 1
                    except Exception as e:
                        print(f"Flask-Mail warning: Could not send email over SMTP. {e}")
                        
            if emails_sent > 0:
                print(f"Successfully notified {emails_sent} pending requesters about new donor {name}.")
            else:
                flash("Donor registered, but automated emails failed. Admin: Please configure your Google App Password in app.py!", "warning")

        return redirect("/")

    return render_template("donor.html")

@app.route("/request",methods=["GET","POST"])
def request_blood():

    if request.method=="POST":

        name=request.form["name"]
        phone=request.form["phone"]
        email=request.form["email"]
        blood=request.form["blood"]
        city=request.form["city"]
        address=request.form.get("address", "N/A")
        pincode_str=request.form.get("pincode", "0")
        pincode = int(pincode_str) if pincode_str.isdigit() else 0

        db=get_db()

        db.execute("INSERT INTO requests(name,phone,email,blood_group,city,address,pincode,date) VALUES(?,?,?,?,?,?,?,date('now'))",
                   (name,phone,email,blood,city,address,pincode))
        db.commit()

        # Added Flash specific to Request Registration
        flash("Your request has been logged successfully. Searching for matching donors...", "info")

        db_donors=db.execute(
        "SELECT * FROM donors WHERE blood_group=?",
        (blood,)).fetchall()
        
        # Convert to dict to allow adding fields and sorting
        donors = [dict(d) for d in db_donors]
        
        # Calculate accurate geodesic distance using pgeocode
        dist_calc = pgeocode.GeoDistance('in')
        
        for d in donors:
            donor_pin = str(d.get('pincode', '0'))
            
            # Fetch straight-line distance in kilometers
            dist_km = dist_calc.query_postal_code(str(pincode), donor_pin)
            
            # Handling invalid pincodes safely
            if math.isnan(dist_km):
                dist_km = 9999.0
            
            # Handling same exact pincodes intelligently using NLP on address keywords
            if dist_km == 0 or dist_km == 0.0:
                dist_km = 1.0  # Default close proximity
                
                # Boost if exact same city name
                if d.get('city', '').strip().lower() == city.strip().lower():
                    dist_km = 0.5
                
                # Check for address string overlap
                req_addr_words = set(address.lower().replace(',', ' ').split())
                don_addr_words = set(d.get('address', '').lower().replace(',', ' ').split())
                
                # If they share meaningful words (gt 3 chars)
                meaningful_req = {w for w in req_addr_words if len(w) > 3}
                meaningful_don = {w for w in don_addr_words if len(w) > 3}
                
                if len(meaningful_req.intersection(meaningful_don)) > 0:
                    dist_km = 0.1 # Very precise geographic tie-breaker match
                    
            d['distance_km'] = round(dist_km, 1)
            
        donors.sort(key=lambda x: (x['distance_km'], str(x.get('address', ''))))

        if donors:
            donor_list = "\\n\\n".join([
                f"Donor Name: {d['name']}\\n"
                f"Age: {d['age']}\\n"
                f"Blood Group: {d['blood_group']}\\n"
                f"Phone: {d['phone']}\\n"
                f"Location: {d['city']} - {d['pincode']}\\n"
                f"Address: {d['address']}\\n"
                f"Distance: ~{d['distance_km']} km away\\n"
                f"Last Donation Date: {d['last_donation'] or 'Never'}"
                for d in donors
            ])

            msg=Message(
            f"URGENT: {blood} Blood Donors Found",
            sender=app.config.get('MAIL_USERNAME', "noreply@bloodbank.com"),
            recipients=[email]
            )

            msg.body=f"""
Dear {name},

We have searched our global database and found {len(donors)} potential matching donor(s) for blood group {blood}:

{donor_list}

Please reach out to them as soon as possible. We wish you the best.

Stay Safe,
Blood Bank Management System
"""
            print(f"\\n--- AUTOMATED EMAIL TO {email} ---")
            print(msg.body)
            print("---------------------------------------\\n")
            # Wrap the email send in a try-except to prevent 500 crashes
            # if the admin hasn't set their real email password yet.
            try:
                mail.send(msg)
                flash(f"Matches found! An email containing the complete donor details has been automatically sent to {email}.", "success")
            except Exception as e:
                print(f"Flask-Mail warning: Could not send email due to invalid credentials. Error: {e}")
                flash("Matches found! However, the automated email failed to send. Admin: Please configure your 16-digit Google App Password in app.py!", "danger")

        else:
             flash(f"We could not find any {blood} donors currently available. Your request is active and we will notify you the moment a match registers.", "warning")

        return render_template("request.html",donors=donors)

    return render_template("request.html")

@app.route("/analytics")
def analytics():

    db=get_db()

    donors=db.execute("SELECT COUNT(*) FROM donors").fetchone()[0]
    requests=db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    solved=db.execute("SELECT COUNT(*) FROM matches").fetchone()[0] if False else 0 # Disabled broken matches count until table logic rebuilt

    return render_template(
        "analytics.html",
        donors=donors,
        requests=requests,
        solved=solved
    )

@app.route("/admin_login",methods=["GET","POST"])
def admin_login():

    if request.method=="POST":

        username=request.form["username"].strip().lower()
        password=request.form["password"].strip()

        db=get_db()

        admin=db.execute(
        "SELECT * FROM admins WHERE username=? AND password=?",
        (username,password)).fetchone()

        if admin:
            session["admin"]=username
            flash("Welcome to the Admin Portal.", "success")
            return redirect("/admin_panel")
        else:
            flash("Invalid credentials. Please try again.", "danger")

    return render_template("admin_login.html")

@app.route("/admin_panel")
def admin_panel():

    if "admin" not in session:
        return redirect("/admin_login")

    db=get_db()

    donors=db.execute("SELECT * FROM donors").fetchall()
    requests=db.execute("SELECT * FROM requests").fetchall()

    return render_template(
    "admin_panel.html",
    donors=donors,
    requests=requests
    )

if __name__=="__main__":
    app.run(debug=True)