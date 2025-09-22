from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin, login_user, LoginManager, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import InputRequired, Length, ValidationError
from flask_migrate import Migrate
from datetime import datetime, timedelta
from sqlalchemy import func, or_
import sqlalchemy as sa
from werkzeug.utils import secure_filename
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SECRET_KEY'] = 'thisisasecretkey'
app.config['UPLOAD_FOLDER'] = 'static/profile_pics'
db = SQLAlchemy(app)
migrate = Migrate(app, db)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ensure upload folder exists
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# --- Database Models ---

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), nullable=False, unique=True)
    password = db.Column(db.String(80), nullable=False)
    profile_pic = db.Column(db.String(255), nullable=True, default='default.jpg')
    bio = db.Column(db.Text, nullable=True)
    daily_calorie_goal = db.Column(db.Integer, nullable=False, default=2000)

    health_data = db.relationship('UserHealthData', backref='owner', lazy=True)
    food_entries = db.relationship('FoodEntry', backref='owner', lazy=True)
    exercise_entries = db.relationship('ExerciseEntry', backref='owner', lazy=True)
    weight_logs = db.relationship('WeightLog', backref='owner', lazy=True)

    # Relationships for social features
    followers = db.relationship('Follow', foreign_keys='Follow.followed_id', backref='followed_user', lazy='dynamic')
    following = db.relationship('Follow', foreign_keys='Follow.follower_id', backref='follower_user', lazy='dynamic')

    # Relationships for achievements (stores UserAchievement objects)
    achievements = db.relationship('UserAchievement', backref='user', lazy='dynamic')


class UserHealthData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tdee = db.Column(db.Float, nullable=True)
    bmi = db.Column(db.Float, nullable=True)
    calories_burned = db.Column(db.Float, nullable=True)
    protein_grams = db.Column(db.Float, nullable=True)
    carb_grams = db.Column(db.Float, nullable=True)
    fat_grams = db.Column(db.Float, nullable=True)
    date_created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


class FoodEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    food_name = db.Column(db.String(100), nullable=False)
    calories = db.Column(db.Integer, nullable=False)
    protein = db.Column(db.Float, nullable=True)
    carbs = db.Column(db.Float, nullable=True)
    fats = db.Column(db.Float, nullable=True)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


class ExerciseEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exercise_name = db.Column(db.String(100), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=True)
    calories_burned = db.Column(db.Integer, nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


class WeightLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    weight = db.Column(db.Float, nullable=False)
    date_logged = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


# Many-to-Many relationship for social features
class Follow(db.Model):
    __tablename__ = 'follows'
    follower_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    followed_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


# Achievements and Badges
class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    badge_icon = db.Column(sa.String(100), nullable=False)


class UserAchievement(db.Model):
    id = db.Column(sa.Integer, primary_key=True)
    user_id = db.Column(sa.Integer, db.ForeignKey('user.id'), nullable=False)
    achievement_id = db.Column(sa.Integer, db.ForeignKey('achievement.id'), nullable=False)
    date_awarded = db.Column(sa.DateTime, default=datetime.utcnow)

    # relationship so ua.achievement gives Achievement object
    achievement = db.relationship('Achievement', backref='user_achievements')


# Food Database
class FoodDatabase(db.Model):
    id = db.Column(sa.Integer, primary_key=True)
    food_name = db.Column(sa.String(100), nullable=False, unique=True)
    calories = db.Column(db.Integer, nullable=False)
    protein = db.Column(db.Float, nullable=False)
    carbs = db.Column(db.Float, nullable=False)
    fats = db.Column(db.Float, nullable=False)


# Recipe Management
class Recipe(db.Model):
    id = db.Column(sa.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    ingredients = db.relationship('RecipeIngredient', backref='recipe', lazy=True)


class RecipeIngredient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey('recipe.id'), nullable=False)
    food_id = db.Column(db.Integer, db.ForeignKey('food_database.id'), nullable=False)
    quantity_grams = db.Column(db.Float, nullable=False)
    food_item = db.relationship('FoodDatabase', backref='ingredients')


# --- WTForms for Login and Registration ---

class RegisterForm(FlaskForm):
    username = StringField(validators=[InputRequired(), Length(min=4, max=20)], render_kw={"placeholder": "Username"})
    password = PasswordField(validators=[InputRequired(), Length(min=8, max=80)], render_kw={"placeholder": "Password"})
    submit = SubmitField('Register')

    def validate_username(self, username):
        existing_user_username = User.query.filter_by(username=username.data).first()
        if existing_user_username:
            raise ValidationError('That username already exists. Please choose a different one.')


class LoginForm(FlaskForm):
    username = StringField(validators=[InputRequired(), Length(min=4, max=20)], render_kw={"placeholder": "Username"})
    password = PasswordField(validators=[InputRequired(), Length(min=8, max=80)], render_kw={"placeholder": "Password"})
    submit = SubmitField('Login')


# --- Routes and Views ---

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user:
            # NOTE: plain-text check (consider hashing)
            if user.password == form.password.data:
                login_user(user)
                flash('Login successful!', 'success')
                return redirect(url_for('home', _=datetime.utcnow().timestamp()))
            else:
                flash('Invalid username or password.', 'danger')
        else:
            flash('Invalid username or password.', 'danger')
    return render_template('login.html', form=form)


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        # NOTE: storing password plain-text (consider hashing with werkzeug.security.generate_password_hash)
        new_user = User(username=form.username.data, password=form.password.data)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('login', _=datetime.utcnow().timestamp()))
    return render_template('register.html', form=form)


@app.route('/home')
@login_required
def home():
    return render_template('index.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# Profile for the current user
@app.route('/profile')
@login_required
def profile():
    health_data_history = UserHealthData.query.filter_by(user_id=current_user.id).order_by(UserHealthData.date_created.desc()).all()

    serialized_history = [
        {
            'tdee': entry.tdee,
            'bmi': entry.bmi,
            'calories_burned': entry.calories_burned,
            'protein_grams': entry.protein_grams,
            'carb_grams': entry.carb_grams,
            'fat_grams': entry.fat_grams,
            'date_created': entry.date_created
        }
        for entry in health_data_history
    ]

    # return actual Achievement objects to template
    achievements = [ua.achievement for ua in current_user.achievements.all()]

    return render_template('profile.html', user=current_user, history=serialized_history, achievements=achievements)


# Public / other user's profile
@app.route('/user/<username>')
@login_required
def user_profile(username):
    user = User.query.filter_by(username=username).first_or_404()

    # show limited public info and their recent health/food (respecting privacy you decide)
    health_data_history = UserHealthData.query.filter_by(user_id=user.id).order_by(UserHealthData.date_created.desc()).limit(10).all()
    # show whether the current user is following them
    following = Follow.query.get((current_user.id, user.id)) is not None
    achievements = [ua.achievement for ua in user.achievements.all()]
    return render_template('user_profile.html', user=user, history=health_data_history, following=following, achievements=achievements)


@app.route('/calculate-calories', methods=['POST'])
@login_required
def calculate_calories():
    data = request.json
    try:
        if not data.get('age') or not data.get('gender') or not data.get('weight') or not data.get('height') or not data.get('activity'):
            return jsonify({'error': 'All fields are required.'}), 400

        age = int(data['age'])
        gender = data['gender']
        weight_kg = float(data['weight'])
        height_cm = float(data['height'])
        activity_level = float(data['activity'])
    except (KeyError, ValueError):
        return jsonify({'error': 'Invalid input data. Please enter numbers for age, weight, and height.'}), 400

    if gender == 'male':
        bmr = 88.362 + (13.397 * weight_kg) + (4.799 * height_cm) - (5.677 * age)
    else:
        bmr = 447.593 + (9.247 * weight_kg) + (3.098 * height_cm) - (4.330 * age)
    tdee = bmr * activity_level

    user_data = UserHealthData(tdee=round(tdee, 2), user_id=current_user.id)
    db.session.add(user_data)
    db.session.commit()

    return jsonify({
        'tdee': round(tdee, 2),
        'gender': gender,
        'age': age,
        'weight': weight_kg,
        'height': height_cm
    })


# --- Other calculator routes (bmi, calories_burned, macros) ---

@app.route('/calculate-bmi', methods=['POST'])
@login_required
def calculate_bmi():
    data = request.json
    try:
        if not data.get('weight') or not data.get('height'):
            return jsonify({'error': 'All fields are required.'}), 400

        weight_kg = float(data['weight'])
        height_m = float(data['height']) / 100
    except (KeyError, ValueError):
        return jsonify({'error': 'Invalid input data. Please enter numbers.'}), 400

    if height_m <= 0:
        return jsonify({'error': 'Height must be greater than 0.'}), 400

    bmi = weight_kg / (height_m ** 2)

    user_data = UserHealthData(bmi=round(bmi, 2), user_id=current_user.id)
    db.session.add(user_data)
    db.session.commit()

    return jsonify({'bmi': round(bmi, 2)})


@app.route('/calculate-calories-burned', methods=['POST'])
@login_required
def calculate_calories_burned():
    data = request.json
    try:
        if not data.get('exercise') or not data.get('duration') or not data.get('weight'):
            return jsonify({'error': 'All fields are required.'}), 400

        met_value = float(data['exercise'])  # MET
        duration_minutes = float(data['duration'])
        weight_kg = float(data['weight'])
    except (KeyError, ValueError):
        return jsonify({'error': 'Invalid input data. Please enter numbers.'}), 400

    calories_burned = (met_value * 3.5 * weight_kg) / 200 * duration_minutes

    user_data = UserHealthData(calories_burned=round(calories_burned, 2), user_id=current_user.id)
    db.session.add(user_data)
    db.session.commit()

    return jsonify({'calories_burned': round(calories_burned, 2)})


@app.route('/calculate-macros', methods=['POST'])
@login_required
def calculate_macros():
    data = request.json
    try:
        if not data.get('total_calories') or not data.get('protein_ratio') or not data.get('carb_ratio') or not data.get('fat_ratio'):
            return jsonify({'error': 'All fields are required.'}), 400

        total_calories = float(data['total_calories'])
        protein_ratio = float(data['protein_ratio'])
        carb_ratio = float(data['carb_ratio'])
        fat_ratio = float(data['fat_ratio'])

    except (KeyError, ValueError):
        return jsonify({'error': 'Invalid input data. Please enter numbers.'}), 400

    if abs(protein_ratio + carb_ratio + fat_ratio - 100) > 0.1:
        return jsonify({'error': 'Ratios must sum to 100%.'}), 400

    protein_grams = (total_calories * (protein_ratio / 100)) / 4
    carb_grams = (total_calories * (carb_ratio / 100)) / 4
    fat_grams = (total_calories * (fat_ratio / 100)) / 9

    user_data = UserHealthData(
        protein_grams=round(protein_grams, 2),
        carb_grams=round(carb_grams, 2),
        fat_grams=round(fat_grams, 2),
        user_id=current_user.id
    )
    db.session.add(user_data)
    db.session.commit()

    return jsonify({
        'protein_grams': round(protein_grams, 2),
        'carb_grams': round(carb_grams, 2),
        'fat_grams': round(fat_grams, 2)
    })


# --- Food Log ---

@app.route('/food_log', methods=['GET', 'POST'])
@login_required
def food_log():
    if request.method == 'POST':
        food_name = request.form.get('food_name')
        calories = request.form.get('calories')
        protein = request.form.get('protein')
        carbs = request.form.get('carbs')
        fats = request.form.get('fats')

        if not food_name or not calories:
            flash('Food name and calories are required!', 'danger')
            return redirect(url_for('food_log', _=datetime.utcnow().timestamp()))

        # convert numeric fields defensively
        try:
            calories_i = int(calories)
        except (TypeError, ValueError):
            calories_i = 0
        try:
            protein_f = float(protein) if protein else 0
        except ValueError:
            protein_f = 0
        try:
            carbs_f = float(carbs) if carbs else 0
        except ValueError:
            carbs_f = 0
        try:
            fats_f = float(fats) if fats else 0
        except ValueError:
            fats_f = 0

        new_entry = FoodEntry(
            food_name=food_name,
            calories=calories_i,
            protein=protein_f,
            carbs=carbs_f,
            fats=fats_f,
            user_id=current_user.id
        )
        db.session.add(new_entry)
        db.session.commit()
        check_achievements(current_user)
        flash('Food entry added successfully!', 'success')
        return redirect(url_for('food_log'))

    today = datetime.utcnow().date()
    today_entries = FoodEntry.query.filter(
        FoodEntry.user_id == current_user.id,
        func.date(FoodEntry.date_created) == today
    ).order_by(FoodEntry.date_created.desc()).all()

    total_calories = sum(entry.calories for entry in today_entries)
    total_protein = sum(entry.protein or 0 for entry in today_entries)
    total_carbs = sum(entry.carbs or 0 for entry in today_entries)
    total_fats = sum(entry.fats or 0 for entry in today_entries)

    calories_remaining = current_user.daily_calorie_goal - total_calories

    return render_template(
        'food_log.html',
        entries=today_entries,
        total_calories=total_calories,
        total_protein=total_protein,
        total_carbs=total_carbs,
        total_fats=total_fats,
        calories_remaining=calories_remaining,
        daily_goal=current_user.daily_calorie_goal
    )


# --- Exercise Log ---

@app.route('/exercise_log', methods=['GET', 'POST'])
@login_required
def exercise_log():
    if request.method == 'POST':
        exercise_name = request.form.get('exercise_name')
        calories_burned = request.form.get('calories_burned')
        duration_minutes = request.form.get('duration_minutes')

        if not exercise_name or not calories_burned:
            flash('Exercise name and calories burned are required!', 'danger')
            return redirect(url_for('exercise_log', _=datetime.utcnow().timestamp()))

        try:
            calories_i = int(calories_burned)
        except (TypeError, ValueError):
            calories_i = 0
        try:
            duration_i = int(duration_minutes) if duration_minutes else 0
        except ValueError:
            duration_i = 0

        new_entry = ExerciseEntry(
            exercise_name=exercise_name,
            calories_burned=calories_i,
            duration_minutes=duration_i,
            user_id=current_user.id
        )
        db.session.add(new_entry)
        db.session.commit()
        flash('Exercise entry added successfully!', 'success')
        return redirect(url_for('exercise_log'))

    today = datetime.utcnow().date()
    today_entries = ExerciseEntry.query.filter(
        ExerciseEntry.user_id == current_user.id,
        func.date(ExerciseEntry.date_created) == today
    ).order_by(ExerciseEntry.date_created.desc()).all()

    total_calories_burned = sum(entry.calories_burned for entry in today_entries)

    return render_template(
        'exercise_log.html',
        entries=today_entries,
        total_calories_burned=total_calories_burned
    )


# --- Weight Tracker ---

@app.route('/weight_tracker', methods=['GET', 'POST'])
@login_required
def weight_tracker():
    if request.method == 'POST':
        weight = request.form.get('weight')
        if not weight:
            flash('Weight is required!', 'danger')
            return redirect(url_for('weight_tracker', _=datetime.utcnow().timestamp()))

        try:
            weight_f = float(weight)
        except ValueError:
            flash('Invalid weight value.', 'danger')
            return redirect(url_for('weight_tracker'))

        new_entry = WeightLog(weight=weight_f, user_id=current_user.id)
        db.session.add(new_entry)
        db.session.commit()
        flash('Weight logged successfully!', 'success')
        return redirect(url_for('weight_tracker'))

    weight_logs = WeightLog.query.filter_by(user_id=current_user.id).order_by(WeightLog.date_logged.desc()).all()

    dates = [log.date_logged.strftime('%Y-%m-%d') for log in weight_logs]
    weights = [log.weight for log in weight_logs]

    # To be displayed from oldest to newest for a proper line graph
    dates.reverse()
    weights.reverse()

    return render_template(
        'weight_tracker.html',
        weight_logs=weight_logs,
        dates=dates,
        weights=weights
    )


# --- Edit Profile ---

@app.route('/edit_profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        current_user.bio = request.form.get('bio')
        try:
            current_user.daily_calorie_goal = int(request.form.get('daily_calorie_goal') or current_user.daily_calorie_goal)
        except ValueError:
            pass

        if 'profile_pic' in request.files:
            file = request.files['profile_pic']
            if file and file.filename != '':
                filename = secure_filename(file.filename)
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(file_path)
                current_user.profile_pic = filename

        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile', _=datetime.utcnow().timestamp()))

    return render_template('edit_profile.html')


# --- Social Routes ---

@app.route('/<username>/follow')
@login_required
def follow(username):
    user_to_follow = User.query.filter_by(username=username).first_or_404()
    if user_to_follow == current_user:
        flash("You cannot follow yourself!", 'danger')
        return redirect(url_for('user_profile', username=username))

    f = Follow.query.get((current_user.id, user_to_follow.id))
    if f is None:
        # insert by PK tuple
        new_follow = Follow(follower_id=current_user.id, followed_id=user_to_follow.id)
        db.session.add(new_follow)
        db.session.commit()
        flash(f'You are now following {username}!', 'success')
    return redirect(url_for('user_profile', username=username))


@app.route('/<username>/unfollow')
@login_required
def unfollow(username):
    user_to_unfollow = User.query.filter_by(username=username).first_or_404()
    f = Follow.query.get((current_user.id, user_to_unfollow.id))
    if f:
        db.session.delete(f)
        db.session.commit()
        flash(f'You have unfollowed {username}.', 'info')
    return redirect(url_for('user_profile', username=username))


# --- Food Database API ---

@app.route('/api/search_food')
def search_food():
    query = request.args.get('q', '')
    if not query:
        return jsonify([])

    foods = FoodDatabase.query.filter(
        FoodDatabase.food_name.ilike(f'%{query}%')
    ).limit(10).all()

    results = [
        {'id': f.id, 'name': f.food_name, 'calories': f.calories, 'protein': f.protein, 'carbs': f.carbs, 'fats': f.fats}
        for f in foods
    ]
    return jsonify(results)


# --- Achievement Logic ---

def check_achievements(user):
    last_7_days = [datetime.utcnow().date() - timedelta(days=i) for i in range(7)]

    all_logged = True
    for day in last_7_days:
        if not db.session.query(FoodEntry).filter(
            FoodEntry.user_id == user.id,
            func.date(FoodEntry.date_created) == day
        ).first():
            all_logged = False
            break

    # Award achievement with id=1 (if exists) per-user
    if all_logged and not user.achievements.filter_by(achievement_id=1).first():
        streak_badge = Achievement.query.get(1)
        if streak_badge:
            # create by foreign keys
            user_ach = UserAchievement(user_id=user.id, achievement_id=streak_badge.id)
            db.session.add(user_ach)
            db.session.commit()
            flash('Congratulations! You earned the "7-Day Streak" badge!', 'success')


# --- Main app execution ---

if __name__ == '__main__':
    if not os.path.exists('static/profile_pics'):
        os.makedirs('static/profile_pics')

    with app.app_context():
        db.create_all()

        # seed achievements if none
        if not Achievement.query.first():
            achievements_to_add = [
                Achievement(name="7-Day Streak", description="Logged food for 7 consecutive days.", badge_icon="streak.png")
            ]
            db.session.bulk_save_objects(achievements_to_add)
            db.session.commit()

        # seed food db if empty
        if not FoodDatabase.query.first():
            food_data = [
                FoodDatabase(food_name="Apple", calories=95, protein=0.5, carbs=25.0, fats=0.3),
                FoodDatabase(food_name="Chicken Breast", calories=165, protein=31.0, carbs=0.0, fats=3.6),
                FoodDatabase(food_name="Broccoli", calories=55, protein=3.7, carbs=11.2, fats=0.6),
                FoodDatabase(food_name="Oats", calories=389, protein=16.9, carbs=66.3, fats=6.9),
                FoodDatabase(food_name="Salmon", calories=208, protein=20.4, carbs=0.0, fats=13.4),
                FoodDatabase(food_name="Greek Yogurt", calories=133, protein=20.0, carbs=8.0, fats=0.0),
                FoodDatabase(food_name="Brown Rice", calories=123, protein=2.7, carbs=25.6, fats=0.9)
            ]
            db.session.bulk_save_objects(food_data)
            db.session.commit()

    app.run(debug=True)
