from flask import g, request, jsonify


def install_preferences(app, db):
    with db() as con:
        con.execute('CREATE TABLE IF NOT EXISTS user_preferences (user_id INTEGER PRIMARY KEY, auto_load INTEGER NOT NULL DEFAULT 1)')

    @app.route('/api/preferences', methods=['GET', 'POST'])
    def preferences():
        with db() as con:
            if request.method == 'POST':
                data = request.get_json(silent=True)
                if not isinstance(data, dict) or type(data.get('auto_load')) is not bool:
                    return jsonify(error='自动加载选项无效'), 400
                con.execute('INSERT INTO user_preferences VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET auto_load=excluded.auto_load', (g.user['id'], int(data['auto_load'])))
            row = con.execute('SELECT auto_load FROM user_preferences WHERE user_id=?', (g.user['id'],)).fetchone()
        return jsonify(auto_load=bool(row['auto_load']) if row else True)
