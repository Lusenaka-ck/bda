import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- Flask App ----------------
app = Flask(__name__)
app.secret_key = "secret_key_change_this"

# ---------------- Database ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "database.db")

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

# ---------------- Initialize Database ----------------
def init_db():
    conn = get_db_connection()
    c = conn.cursor()

    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            package TEXT,
            invoiced_amount REAL,
            balance REAL,
            password TEXT NOT NULL
        )
    ''')

    # Payments table
    c.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            reference_code TEXT NOT NULL,
            payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Pending',
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')

    # Default admin user
    admin_email = "karomboracedric@gmail.com"
    admin_exists = c.execute('SELECT * FROM users WHERE email = ?', (admin_email,)).fetchone()
    if not admin_exists:
        password = generate_password_hash("1234")
        c.execute('''
            INSERT INTO users (full_name, email, phone, package, invoiced_amount, balance, password)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', ("Lusenaka", admin_email, "0799104086", "Comprehensive", 7500, 7500, password))
        print("Lusenaka created: email='karomboracedric@gmail.com', password='1234'")

    conn.commit()
    conn.close()

# Run DB init at startup
init_db()


# ---------------- Routes ----------------
@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


# -------- Dashboard --------
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html')


# -------- Register --------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email'].strip()
        phone = request.form['phone']
        package = request.form['package']
        invoiced_amount = 4000 if package.lower() == "standard" else 7500
        password = generate_password_hash(request.form['password'])

        conn = get_db_connection()
        try:
            conn.execute(
                'INSERT INTO users (full_name, email, phone, package, invoiced_amount, balance, password) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (full_name, email, phone, package, invoiced_amount, invoiced_amount, password)
            )
            conn.commit()
            flash("Registration successful. You can now log in.", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Email already registered. Try logging in.", "danger")
        finally:
            conn.close()

    return render_template('register.html')


# -------- Login --------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['full_name']
            session['user_email'] = user['email']
            flash("Login successful", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid email or password", "danger")
    return render_template('login.html')


# -------- Logout --------
@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for('login'))


# -------- Make Payment --------
@app.route('/make_payment', methods=['GET', 'POST'])
def make_payment():
    if 'user_id' not in session:
        flash("You must log in to make a payment.", "danger")
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

    if request.method == 'POST':
        try:
            amount = float(request.form['amount'])
            reference_code = request.form['reference_code'].strip()

            if amount <= 0:
                flash("Amount must be greater than zero.", "danger")
                return redirect(url_for('make_payment'))
            if not reference_code:
                flash("Reference code is required.", "danger")
                return redirect(url_for('make_payment'))

            conn.execute(
                'INSERT INTO payments (user_id, amount, reference_code, status) VALUES (?, ?, ?, ?)',
                (user_id, amount, reference_code, "Pending")
            )
            conn.commit()
            flash(f"Payment submitted! Awaiting approval. Reference: {reference_code}", "success")
            return redirect(url_for('make_payment'))
        except ValueError:
            flash("Invalid amount entered.", "danger")

    payments = conn.execute(
        'SELECT * FROM payments WHERE user_id = ? ORDER BY payment_date DESC', (user_id,)
    ).fetchall()
    conn.close()
    return render_template('payments.html', user=user, payments=payments)


def admin_required():
    return (
        'user_id' in session and
        session.get('user_email') == "karomboracedric@gmail.com"
    )
@app.route('/userz', methods=['GET', 'POST'])
def userz():
    if not admin_required():
        return "Access denied: Admins only", 403

    conn = get_db_connection()

    # -------- Delete User --------
    if request.method == 'POST':
        user_id_to_delete = request.form.get('delete_user_id')
        if user_id_to_delete:
            admin_email = "karomboracedric@gmail.com"
            user = conn.execute(
                'SELECT * FROM users WHERE id = ?',
                (user_id_to_delete,)
            ).fetchone()

            if user and user['email'] != admin_email:
                conn.execute('DELETE FROM payments WHERE user_id = ?', (user_id_to_delete,))
                conn.execute('DELETE FROM users WHERE id = ?', (user_id_to_delete,))
                flash("User deleted successfully.", "success")
            else:
                flash("Cannot delete admin user.", "danger")

            conn.commit()

    # -------- Fetch Users with Approved Payments Only --------
    users = conn.execute('''
        SELECT 
            u.id,
            u.full_name,
            u.email,
            u.phone,
            u.package,
            u.invoiced_amount,
            IFNULL(SUM(
                CASE WHEN p.status = 'Approved' THEN p.amount ELSE 0 END
            ), 0) AS total_paid,
            (u.invoiced_amount - IFNULL(SUM(
                CASE WHEN p.status = 'Approved' THEN p.amount ELSE 0 END
            ), 0)) AS balance
        FROM users u
        LEFT JOIN payments p ON u.id = p.user_id
        GROUP BY u.id
    ''').fetchall()

    conn.close()
    return render_template('userz.html', users=users)

@app.route('/paid', methods=['GET', 'POST'])
def paid():
    if not admin_required():
        return "Access denied: Admins only", 403

    conn = get_db_connection()

    # -------- Approve / Disapprove --------
    if request.method == 'POST':
        payment_id = request.form.get('payment_id')
        action = request.form.get('action')

        if payment_id and action:
            if action == 'approve':
                conn.execute(
                    'UPDATE payments SET status = "Approved" WHERE id = ?',
                    (payment_id,)
                )
                flash("Payment approved.", "success")

            elif action == 'disapprove':
                conn.execute(
                    'UPDATE payments SET status = "Disapproved" WHERE id = ?',
                    (payment_id,)
                )
                flash("Payment disapproved.", "danger")

            conn.commit()

    # -------- Fetch All Payments --------
    payments = conn.execute('''
        SELECT 
            p.id,
            p.amount,
            p.reference_code,
            p.payment_date,
            p.status,
            u.full_name,
            u.email
        FROM payments p
        JOIN users u ON u.id = p.user_id
        ORDER BY p.payment_date DESC
    ''').fetchall()

    conn.close()
    return render_template('paid.html', payments=payments)

@app.route('/about')
def about():
    return render_template('about.html')



# ---------------- Run App ----------------
if __name__ == '__main__':
    app.run(debug=True)
