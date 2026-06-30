"""Sample file with deliberate problems — use it to try the reviewer.

Paste this into the app (or upload it) to see the AI and the static
analysers flag the issues below.
"""

import os  # unused import


def divide(a, b):  # missing type hints and docstring
    result = eval(str(a) + "/" + str(b))  # eval is dangerous + slow
    return result


def get_user(user_id):
    query = "SELECT * FROM users WHERE id = " + str(user_id)  # SQL injection risk
    password = "admin123"  # hardcoded credential
    return query, password


def process(items):
    # Inefficient: rebuilds the list on every iteration
    output = []
    for i in range(len(items)):
        output = output + [items[i] * 2]
    return output
