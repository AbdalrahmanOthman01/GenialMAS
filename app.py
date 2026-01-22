from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from wtforms import StringField, PasswordField, SubmitField, SelectField, IntegerField, BooleanField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, ValidationError
import os
import random
import logging
from config import Config, DevelopmentConfig, ProductionConfig
from models import db

# Initialize Flask app
app = Flask(__name__)
app.config.from_object(DevelopmentConfig if os.getenv('FLASK_ENV') == 'development' else ProductionConfig)

# Force debug mode for troubleshooting
app.config['DEBUG'] = True

# Initialize CSRF protection
csrf = CSRFProtect(app)

# Set up logging - general logger
general_logger = logging.getLogger('general')
general_logger.setLevel(logging.INFO)
general_handler = logging.FileHandler('millionaire_general.log')
general_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
general_handler.setFormatter(general_formatter)
general_logger.addHandler(general_handler)

# Users activity logger
users_logger = logging.getLogger('users')
users_logger.setLevel(logging.INFO)
users_handler = logging.FileHandler('millionaire_users.log')
users_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
users_handler.setFormatter(users_formatter)
users_logger.addHandler(users_handler)

# Tournament logger
tournament_logger = logging.getLogger('tournament')
tournament_logger.setLevel(logging.INFO)
tournament_handler = logging.FileHandler('millionaire_tournament.log')
tournament_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
tournament_handler.setFormatter(tournament_formatter)
tournament_logger.addHandler(tournament_handler)

# Error logger
error_logger = logging.getLogger('error')
error_logger.setLevel(logging.ERROR)
error_handler = logging.FileHandler('millionaire_errors.log')
error_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
error_handler.setFormatter(error_formatter)
error_logger.addHandler(error_handler)

# Forms
class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=50)])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=50)])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    admin_password = PasswordField('Admin Password', validators=[DataRequired()])
    submit = SubmitField('Register')

class QuestionForm(FlaskForm):
    question = TextAreaField('Question', validators=[DataRequired()])
    option1 = StringField('Option 1', validators=[DataRequired()])
    option2 = StringField('Option 2', validators=[DataRequired()])
    option3 = StringField('Option 3', validators=[DataRequired()])
    option4 = StringField('Option 4', validators=[DataRequired()])
    correct_option = SelectField('Correct Option', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4')],
                                validators=[DataRequired()], coerce=int)
    category_id = SelectField('Category', validators=[DataRequired()], coerce=int)
    submit = SubmitField('Add Question')

class TeamForm(FlaskForm):
    team_name = StringField('Team Name', validators=[DataRequired(), Length(min=1, max=100)])
    score = IntegerField('Score', default=0, validators=[NumberRange(min=0)])
    is_team = BooleanField('Is Team (not individual)')
    submit = SubmitField('Add Team')

class TournamentSelectionForm(FlaskForm):
    team1_id = SelectField('Team 1', validators=[DataRequired()], coerce=int)
    team2_id = SelectField('Team 2', validators=[DataRequired()], coerce=int)
    submit = SubmitField('Start Tournament')

class IndividualSelectionForm(FlaskForm):
    team_id = SelectField('Team', validators=[DataRequired()], coerce=int)
    submit = SubmitField('Start Tournament')

class CategoryForm(FlaskForm):
    category_name = StringField('Category Name', validators=[DataRequired(), Length(min=1, max=100)])
    submit = SubmitField('Add Category')

# Custom validators
def validate_team_selection(form, field):
    if field.data == form.team1_id.data:
        raise ValidationError('Cannot select the same team twice')

# Routes
@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('main_menu'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'username' in session:
        return redirect(url_for('main_menu'))

    form = LoginForm()
    if form.validate_on_submit():
        username = form.username.data
        password = form.password.data

        if db.authenticate_user(username, password):
            users_logger.info(f"User {username} logged in successfully")
            session['username'] = username
            session.permanent = True
            flash('Login successful!', 'success')
            return redirect(url_for('main_menu'))
        else:
            users_logger.warning(f"Failed login attempt for user {username}")
            flash('Invalid username or password', 'error')

    return render_template('login.html', form=form)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'username' in session:
        return redirect(url_for('main_menu'))

    form = RegisterForm()
    if form.validate_on_submit():
        username = form.username.data
        password = form.password.data
        admin_password = form.admin_password.data

        success, message = db.register_user(username, password, admin_password)
        if success:
            users_logger.info(f"User {username} registered successfully")
            flash(message, 'success')
            return redirect(url_for('login'))
        else:
            users_logger.warning(f"Failed registration for user {username}: {message}")
            flash(message, 'error')

    return render_template('register.html', form=form)

@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('You have been logged out', 'info')
    return redirect(url_for('login'))

@app.route('/main_menu')
def main_menu():
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template('main_menu.html', username=session['username'])

@app.route('/question_bank', methods=['GET', 'POST'])
def question_bank():
    if 'username' not in session:
        return redirect(url_for('login'))

    form = QuestionForm()
    category_form = CategoryForm()

    # Update category choices
    categories = db.get_categories()
    form.category_id.choices = [(cat[0], cat[1]) for cat in categories]

    # Handle question form
    if form.validate_on_submit() and 'add_question' in request.form:
        question = form.question.data
        options = [form.option1.data, form.option2.data, form.option3.data, form.option4.data]
        correct_option = form.correct_option.data
        category_id = form.category_id.data

        success, message = db.add_question(question, options, correct_option, category_id, session['username'])
        if success:
            users_logger.info(f"User {session['username']} added a question")
            flash(message, 'success')
            return redirect(url_for('question_bank'))
        else:
            users_logger.warning(f"User {session['username']} failed to add question: {message}")
            flash(message, 'error')

    # Handle category form
    if category_form.validate_on_submit() and 'add_category' in request.form:
        success, message = db.add_category(category_form.category_name.data)
        if success:
            users_logger.info(f"User {session['username']} added category {category_form.category_name.data}")
            flash(message, 'success')
            return redirect(url_for('question_bank'))
        else:
            users_logger.warning(f"User {session['username']} failed to add category: {message}")
            flash(message, 'error')

    # Get questions
    questions = db.get_questions()
    return render_template('question_bank.html', form=form, category_form=category_form,
                         questions=questions, categories=categories)

@app.route('/delete_question/<int:question_id>', methods=['POST'])
def delete_question(question_id):
    if 'username' not in session:
        return redirect(url_for('login'))

    success, message = db.delete_question(question_id, session['username'])
    flash(message, 'success' if success else 'error')
    return redirect(url_for('question_bank'))

@app.route('/teams', methods=['GET', 'POST'])
def teams():
    if 'username' not in session:
        return redirect(url_for('login'))

    form = TeamForm()
    if form.validate_on_submit():
        team_name = form.team_name.data
        score = form.score.data
        is_team = 1 if form.is_team.data else 0

        success, message = db.add_team(team_name, score, is_team)
        if success:
            users_logger.info(f"User {session['username']} added team {team_name}")
        else:
            users_logger.warning(f"User {session['username']} failed to add team {team_name}: {message}")
        flash(message, 'success' if success else 'error')
        if success:
            return redirect(url_for('teams'))

    teams_data = db.get_teams()
    return render_template('teams.html', form=form, teams=teams_data)

@app.route('/delete_team/<int:team_id>', methods=['POST'])
def delete_team(team_id):
    if 'username' not in session:
        return redirect(url_for('login'))

    # For simplicity, allow deletion by any logged-in user
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM teams WHERE id = ?", (team_id,))
        conn.commit()
        conn.close()
        users_logger.info(f"User {session['username']} deleted team {team_id}")
        flash('Team deleted successfully', 'success')
    except Exception as e:
        error_logger.error(f"Delete team error for user {session['username']}, team {team_id}: {e}")
        flash('Failed to delete team', 'error')

    return redirect(url_for('teams'))

@app.route('/update_team_score/<int:team_id>', methods=['POST'])
def update_team_score(team_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401

    try:
        data = request.get_json()
        if not data or 'score' not in data:
            return jsonify({'success': False, 'message': 'Invalid data'}), 400

        new_score = int(data['score'])
        if new_score < 0:
            return jsonify({'success': False, 'message': 'Score cannot be negative'}), 400

        # Update score in database
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE teams SET score = ? WHERE id = ?", (new_score, team_id))
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'message': 'Score updated successfully'})

    except ValueError:
        return jsonify({'success': False, 'message': 'Invalid score value'}), 400
    except Exception as e:
        logging.error(f"Update team score error: {e}")
        return jsonify({'success': False, 'message': 'Database error'}), 500

@app.route('/update_question/<int:question_id>', methods=['POST'])
def update_question(question_id):
    if 'username' not in session:
        return jsonify({'success': False, 'message': 'Not logged in'}), 401

    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'Invalid data'}), 400

        required_fields = ['question', 'option1', 'option2', 'option3', 'option4', 'correct_option', 'category_id']
        for field in required_fields:
            if field not in data or not str(data[field]).strip():
                return jsonify({'success': False, 'message': f'{field} is required'}), 400

        # Validate correct_option
        correct_option = int(data['correct_option'])
        if correct_option not in [1, 2, 3, 4]:
            return jsonify({'success': False, 'message': 'Correct option must be 1-4'}), 400

        # Update question in database
        conn = db.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE questions
            SET question = ?, option1 = ?, option2 = ?, option3 = ?, option4 = ?, correct_option = ?, category_id = ?
            WHERE id = ?
        """, (
            data['question'].strip(),
            data['option1'].strip(),
            data['option2'].strip(),
            data['option3'].strip(),
            data['option4'].strip(),
            correct_option,
            int(data['category_id']),
            question_id
        ))
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'message': 'Question updated successfully'})

    except ValueError as e:
        return jsonify({'success': False, 'message': 'Invalid data format'}), 400
    except Exception as e:
        logging.error(f"Update question error: {e}")
        return jsonify({'success': False, 'message': 'Database error'}), 500

@app.route('/select_category/<int:category_id>')
def select_category(category_id):
    if 'username' not in session:
        return redirect(url_for('login'))

    if 'tournament_mode' not in session or session['tournament_mode'] != 'teams':
        return redirect(url_for('mode_selection'))

    # Store selected category in session
    session['selected_category'] = category_id

    # Redirect back to tournament to load question from selected category
    return redirect(url_for('tournament'))

@app.route('/select_category_post', methods=['POST'])
def select_category_post():
    if 'username' not in session:
        return redirect(url_for('login'))

    if 'tournament_mode' not in session or session['tournament_mode'] != 'teams':
        return redirect(url_for('mode_selection'))

    category_id = request.form.get('category_id')
    if not category_id:
        flash('Please select a category', 'error')
        return redirect(url_for('tournament'))

    try:
        category_id = int(category_id)
        # Store selected category in session
        session['selected_category'] = category_id

        # Redirect back to tournament to load question from selected category
        return redirect(url_for('tournament'))
    except (ValueError, TypeError):
        flash('Invalid category selected', 'error')
        return redirect(url_for('tournament'))

@app.route('/mode_selection')
def mode_selection():
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template('mode_selection.html')

@app.route('/team_selection', methods=['GET', 'POST'])
def team_selection():
    if 'username' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        team1_id = request.form.get('team1_id')
        team2_id = request.form.get('team2_id')
        questions_per_team = request.form.get('questions_per_team', '5')

        if not team1_id or not team2_id:
            flash('Please select both teams', 'error')
        elif team1_id == team2_id:
            flash('Please select two different teams', 'error')
        else:
            try:
                questions_per_team = int(questions_per_team)
                if questions_per_team < 1 or questions_per_team > 50:
                    questions_per_team = 5
            except (ValueError, TypeError):
                questions_per_team = 5

            session['tournament_mode'] = 'teams'
            session['selected_team1'] = team1_id
            session['selected_team2'] = team2_id
            session['questions_per_team'] = questions_per_team
            session['question_sequence'] = [str(team1_id), str(team2_id)] * questions_per_team
            session['current_question_index'] = 0
            session['current_team'] = str(team1_id)
            session['team_scores'] = {str(team1_id): 0, str(team2_id): 0}
            session['team_questions_answered'] = {str(team1_id): 0, str(team2_id): 0}
            session['question_count'] = 0  # Initialize question count
            tournament_logger.info(f"Teams tournament started: team1={team1_id}, team2={team2_id}, questions_per_team={questions_per_team}, sequence={session['question_sequence']}")
            return redirect(url_for('tournament'))

    form = TournamentSelectionForm()
    teams_data = db.get_teams(is_team=1)
    form.team1_id.choices = [(team[0], team[1]) for team in teams_data]
    form.team2_id.choices = [(team[0], team[1]) for team in teams_data]

    return render_template('team_selection.html', form=form)

@app.route('/individual_selection', methods=['GET', 'POST'])
def individual_selection():
    if 'username' not in session:
        return redirect(url_for('login'))

    form = IndividualSelectionForm()
    individuals = db.get_teams(is_team=0)
    form.team_id.choices = [(team[0], team[1]) for team in individuals]

    if form.validate_on_submit():
        team_id = form.team_id.data
        session['tournament_mode'] = 'individual'
        session['selected_team1'] = team_id
        session['individual_score'] = 0
        return redirect(url_for('tournament'))

    return render_template('individual_selection.html', form=form)

@app.route('/tournament', methods=['GET', 'POST'])
def tournament():
    if 'username' not in session:
        return redirect(url_for('login'))

    if 'tournament_mode' not in session:
        return redirect(url_for('mode_selection'))

    mode = session['tournament_mode']

    tournament_logger.info(f"Tournament route called, method={request.method}, mode={mode}")

    if request.method == 'POST':
        # Handle answer submission
        answer_value = request.form.get('answer', '0')
        if not answer_value or answer_value == '':
            answer_value = '0'
        selected_option = int(answer_value)
        current_question = session.get('current_question')

        if current_question and 0 <= selected_option <= 3:
            correct_option = current_question[6]
            is_correct = selected_option + 1 == correct_option

            tournament_logger.info(f"Tournament POST: selected_option={selected_option}, correct_option={correct_option}, is_correct={is_correct}, mode={mode}")

            if mode == 'individual':
                if is_correct:
                    session['individual_score'] = session.get('individual_score', 0) + 1
                session['question_count'] = session.get('question_count', 0) + 1
            else:
                # Teams mode
                team_questions_answered = session.get('team_questions_answered', {})
                current_team = session['current_team']
                questions_per_team = session.get('questions_per_team', 5)

                tournament_logger.info(f"Teams mode: current_team={current_team}, team_questions_answered={team_questions_answered}")

                # Increment questions answered for current team
                team_questions_answered[str(current_team)] = team_questions_answered.get(str(current_team), 0) + 1
                session['team_questions_answered'] = team_questions_answered

                tournament_logger.info(f"After increment: team_questions_answered={team_questions_answered}")

                if is_correct:
                    # Update team score in database
                    try:
                        # Get current score from database
                        conn = db.get_connection()
                        cursor = conn.cursor()
                        cursor.execute("SELECT score FROM teams WHERE id = ?", (current_team,))
                        result = cursor.fetchone()
                        current_db_score = result[0] if result else 0

                        # Increment score
                        new_score = current_db_score + 1

                        # Update database
                        cursor.execute("UPDATE teams SET score = ? WHERE id = ?", (new_score, current_team))
                        conn.commit()

                        # Update session scores
                        team_scores = session.get('team_scores', {})
                        team_scores[str(current_team)] = team_scores.get(str(current_team), 0) + 1
                        session['team_scores'] = team_scores

                        tournament_logger.info(f"Score updated: team_scores={team_scores}")

                    except Exception as e:
                        error_logger.error(f"Error updating team score in database: {e}")
                        # Fallback to session-only update
                        team_scores = session.get('team_scores', {})
                        team_scores[str(current_team)] = team_scores.get(str(current_team), 0) + 1
                        session['team_scores'] = team_scores
                    finally:
                        if 'conn' in locals():
                            conn.close()

                # Advance to next question in sequence
                session['current_question_index'] += 1
                question_sequence = session['question_sequence']
                tournament_logger.info(f"Before advance: current_question_index={session['current_question_index']}, question_sequence={question_sequence}")
                if session['current_question_index'] >= len(question_sequence):
                    tournament_logger.info("Ending tournament")
                    return redirect(url_for('end_tournament'))
                else:
                    session['current_team'] = question_sequence[session['current_question_index']]
                    tournament_logger.info(f"Switched to current_team={session['current_team']}")

                session['question_count'] += 1

        # Load next question
        return redirect(url_for('tournament'))

    # GET request - show question or category selection
    categories = db.get_categories()
    if not categories:
        flash('No categories available. Please add categories first.', 'error')
        return redirect(url_for('question_bank'))

    context = {
        'mode': mode,
        'question_count': session.get('question_count', 0),
        'categories': categories
    }

    if mode == 'individual':
        context['score'] = session.get('individual_score', 0)
        # For individual mode, always show question (no category selection)
        question = None
        if not session.get('current_question'):
            # Get random question from random category
            selected_category = random.choice(categories)
            questions = db.get_questions(category_id=selected_category[0])

            if not questions:
                flash('No questions available in selected category.', 'error')
                return redirect(url_for('question_bank'))

            question = random.choice(questions)
            session['current_question'] = question

        context['question'] = session.get('current_question')

    else:
        # Teams mode - check if category was selected
        selected_category_id = session.get('selected_category')

        if selected_category_id:
            # Category was selected, load question from that category
            questions = db.get_questions(category_id=selected_category_id)

            if not questions:
                # No questions in selected category, clear selection and show category selection again
                session.pop('selected_category', None)
                flash('No questions available in selected category. Please choose another category.', 'warning')
                context['question'] = None
            else:
                question = random.choice(questions)
                session['current_question'] = question
                context['question'] = question
                # Clear selected category so next question requires new selection
                session.pop('selected_category', None)
        else:
            # No category selected, show category selection
            context['question'] = None

        # Add team information
        team_scores = session.get('team_scores', {})
        team1_name = db.get_team_name(session['selected_team1'])
        team2_name = db.get_team_name(session['selected_team2'])
        context.update({
            'team1_name': team1_name,
            'team2_name': team2_name,
            'team1_score': team_scores.get(str(session['selected_team1']), 0),
            'team2_score': team_scores.get(str(session['selected_team2']), 0),
            'current_team_name': db.get_team_name(session['current_team'])
        })

    return render_template('tournament.html', **context)

@app.route('/end_tournament')
def end_tournament():
    if 'username' not in session:
        return redirect(url_for('login'))

    mode = session.get('tournament_mode', 'individual')

    if mode == 'individual':
        score = session.get('individual_score', 0)
        team_name = db.get_team_name(session['selected_team1'])
        message = f"Tournament Complete! {team_name} scored {score} points."
    else:
        team_scores = session.get('team_scores', {})
        team1_name = db.get_team_name(session['selected_team1'])
        team2_name = db.get_team_name(session['selected_team2'])
        team1_score = team_scores.get(str(session['selected_team1']), 0)
        team2_score = team_scores.get(str(session['selected_team2']), 0)
        message = f"Tournament Complete!\n{team1_name}: {team1_score} vs {team2_name}: {team2_score}"

    # Clear tournament session data
    keys_to_remove = ['tournament_mode', 'selected_team1', 'selected_team2',
                     'current_team', 'team_scores', 'individual_score',
                     'current_question', 'question_count', 'question_sequence',
                     'current_question_index', 'team_questions_answered', 'selected_category']
    for key in keys_to_remove:
        session.pop(key, None)

    flash(message, 'info')
    return redirect(url_for('main_menu'))

@app.route('/timer')
def timer():
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template('timer.html')

# Static file serving
@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

# Error handlers
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(e):
    logging.error(f"Internal server error: {e}")
    return render_template('500.html'), 500

# Template context processor
@app.context_processor
def inject_user():
    return {'user': session.get('username')}

if __name__ == '__main__':
    port = 5000
    print(f"\n{'='*60}")
    print("🎉 Who Wants to Be a Millionaire Server Started!")
    print(f"{'='*60}")
    print(f"🌐 Local Server: http://localhost:{port}")
    print(f"🌐 Network Server: http://0.0.0.0:{port}")
    print(f"🔧 Debug Mode: {'ON' if app.config['DEBUG'] else 'OFF'}")
    print(f"{'='*60}\n")

    app.run(debug=app.config['DEBUG'], host='0.0.0.0', port=port)
