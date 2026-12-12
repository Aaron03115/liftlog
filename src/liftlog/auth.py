"""Accounts: sign up, log in, log out, and the login_required decorator."""

import functools
from urllib.parse import urlsplit

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import EmailField, PasswordField, StringField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp

from liftlog.db import db
from liftlog.models import User

bp = Blueprint("auth", __name__)

MIN_PASSWORD_LENGTH = 8
# Deliberately loose: the real check is that the person can sign in with it.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
# Checked against when an email is unknown, so a failed login takes as long either way
# and timing does not reveal which emails have accounts.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


class SignupForm(FlaskForm):
    display_name = StringField("Name", validators=[DataRequired(), Length(max=80)])
    email = EmailField(
        "Email",
        filters=[normalize_email],
        validators=[
            DataRequired(),
            Length(max=254),
            Regexp(EMAIL_PATTERN, message="Enter a valid email address."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(
                min=MIN_PASSWORD_LENGTH,
                max=200,
                message=f"Use at least {MIN_PASSWORD_LENGTH} characters.",
            ),
        ],
    )
    confirm = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="The passwords don't match.")],
    )


class LoginForm(FlaskForm):
    email = EmailField("Email", filters=[normalize_email], validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])


@bp.before_app_request
def load_current_user() -> None:
    """Make the logged-in user, if any, available as g.user."""
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id is not None else None
    if user_id is not None and g.user is None:
        session.clear()  # the account no longer exists


def login_required(view):
    """Send visitors who aren't logged in to the login page, then back here."""

    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)

    return wrapped


def safe_next(target: str | None) -> str | None:
    """Allow only same-site paths as a redirect target, to prevent open redirects."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or "\\" in target:
        return None
    return target


def _start_session(user: User) -> None:
    session.clear()  # drop anything from before logging in (session fixation)
    session["user_id"] = user.id


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user is not None:
        return redirect(url_for("pages.index"))
    form = SignupForm()
    if form.validate_on_submit():
        exists = db.session.scalar(db.select(User.id).filter_by(email=form.email.data))
        if exists is None:
            user = User(
                display_name=form.display_name.data.strip(),
                email=form.email.data,
                password_hash=generate_password_hash(form.password.data),
            )
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:  # someone signed up with the same email at the same moment
                db.session.rollback()
            else:
                _start_session(user)
                flash(f"Welcome to LiftLog, {user.display_name}!", "success")
                return redirect(url_for("pages.index"))
        form.email.errors.append("An account with this email already exists. Try logging in.")
    # Reaching here on a POST means the submission was rejected.
    return render_template("auth/signup.html", form=form), 422 if request.method == "POST" else 200


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("pages.index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.scalar(db.select(User).filter_by(email=form.email.data))
        password_hash = user.password_hash if user else _DUMMY_HASH
        if check_password_hash(password_hash, form.password.data) and user is not None:
            _start_session(user)
            return redirect(safe_next(request.args.get("next")) or url_for("pages.index"))
        # The same message either way, so it doesn't reveal which emails have accounts.
        form.form_errors.append("Incorrect email or password.")
    return render_template("auth/login.html", form=form), 422 if request.method == "POST" else 200


@bp.post("/logout")
def logout():
    session.clear()
    flash("You've been logged out.", "info")
    return redirect(url_for("pages.index"))
