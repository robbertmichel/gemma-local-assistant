"""Owner authentication for the loopback/SSH-tunnel interface; no LAN listener."""

from datetime import timedelta
import hmac
import secrets

from flask import abort,jsonify,redirect,render_template,request,session
from gemma_config import setting
from web.access_sessions import PasswordChecks,Sessions


def install(app) -> None:
    app.config['GEMMA_WEB_PASSWORD_HASH']=setting('web','password_hash')
    app.config.update(SECRET_KEY=setting('web','session_secret') or None,
        SESSION_COOKIE_NAME='gemma_'+(setting('web','instance_id') or 'unconfigured'),
        SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',
        SESSION_COOKIE_SECURE=False,SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=int(setting('web','session_hours'))))
    sessions=Sessions();passwords=PasswordChecks()
    app.extensions['gemma_sessions']=sessions

    def configured() -> bool:
        return bool(app.config['GEMMA_WEB_PASSWORD_HASH'])

    def csrf_token() -> str:
        if 'csrf' not in session:session['csrf']=secrets.token_urlsafe(32)
        return session['csrf']

    app.jinja_env.globals['csrf_token']=csrf_token

    def rejected(reason, *, expected=False, received=False):
        # Diagnose browser failures without logging passwords, cookies or tokens.
        app.logger.warning('Gemma access rejected: reason=%s method=%s endpoint=%s cookie=%s session_token=%s submitted_token=%s origin_matches=%s',
            reason,request.method,request.endpoint,
            app.config['SESSION_COOKIE_NAME'] in request.cookies,bool(expected),bool(received),
            request.headers.get('Origin')==request.host_url.rstrip('/'))
        abort(403)

    def check_csrf() -> None:
        expected=session.get('csrf','')
        received=request.form.get('csrf','') if request.endpoint in {'gemma_login','gemma_logout'} else request.headers.get('X-Gemma-CSRF','')
        if (not isinstance(expected,str) or not expected or not received
                or not hmac.compare_digest(expected.encode(),received.encode())):
            rejected('csrf',expected=expected,received=received)

    @app.before_request
    def require_owner():
        # Do not mask a queued trusted-host routing failure with a login response.
        if request.routing_exception is not None:return None
        public_navigation=(request.method in {'GET','HEAD'} and request.path in {'/','/login'}
            and request.headers.get('Sec-Fetch-Mode')=='navigate'
            and request.headers.get('Sec-Fetch-Dest')=='document')
        if request.headers.get('Sec-Fetch-Site')=='cross-site' and not public_navigation:
            rejected('cross-site')
        if request.method not in {'GET','HEAD','OPTIONS'}:
            origin=request.headers.get('Origin')
            if origin and origin!=request.host_url.rstrip('/'):rejected('origin')
        if app.testing and app.config.get('TEST_WEB_AUTH_BYPASS'):
            return None
        if request.endpoint in {'static','health'}:return None
        if request.endpoint=='gemma_login':
            if request.method=='POST':
                request.max_content_length=4096
                if not configured():rejected('setup-required')
                check_csrf()
            return None
        if not configured() or not sessions.valid(session.get('sid')):
            if request.path.startswith('/api/'):
                return jsonify(error='Sign in to Gemma.'),401
            return redirect('/login')
        if request.method not in {'GET','HEAD','OPTIONS'}:check_csrf()
        return None

    @app.route('/login',methods=['GET','POST'])
    def gemma_login():
        error='';status=200
        if request.method=='POST':
            accepted=passwords.check(request.form.get('password',''),app.config['GEMMA_WEB_PASSWORD_HASH'])
            if accepted:
                session.clear();session.permanent=True
                session['sid']=sessions.issue(app.permanent_session_lifetime.total_seconds())
                csrf_token()
                return redirect('/')
            error='Too many attempts. Wait a minute and try again.' if accepted is None else 'Password not recognised.'
            status=429 if accepted is None else 401
        return render_template('login.html',configured=configured(),error=error),status

    @app.post('/logout')
    def gemma_logout():
        sessions.revoke(session.get('sid'));session.clear()
        return redirect('/login')

    @app.after_request
    def private_response(response):
        response.headers['X-Frame-Options']='DENY'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='same-origin'
        response.headers['Content-Security-Policy']="frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
        if request.endpoint!='static':response.headers['Cache-Control']='no-store'
        return response
