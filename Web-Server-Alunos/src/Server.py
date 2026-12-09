import os
import logging
import argparse
import secrets
import json
import hashlib

from datetime import datetime, date
from functools import wraps
from getpass import getpass

from flask import (
    Flask, Blueprint, request, jsonify, session, redirect,
    make_response, url_for, render_template, g
)

from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity, get_jwt
)
from flasgger import Swagger, swag_from, LazyJSONEncoder
from sqlalchemy import create_engine, text, Column, String, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.exc import IntegrityError
import phonenumbers

CONFIG_PATH = ""

app = Flask(__name__)

DB_USER = "Diogo"
DB_PASSWORD = "Alunos_dev"
## DB_PASSWORD = os.getenv("DB_PASSWORD", ""), depois faço a parte de colocar a password no .env, mas agora não tenho tempo para isso
DB_HOST = "mysql-db"
DB_PORT = 3306
DB_NAME = "Alunos"

DATABASE_URL = (
    f"mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "teste")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 28800

CORS(app)
db = SQLAlchemy(app)
jwt = JWTManager(app)
bcrypt = Bcrypt(app)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

logging.basicConfig(level=logging.DEBUG)

## Swagger(app, template_file='../swagger/definitions.yaml'), proxima vez faço o swagger funcionar, mas agora não tenho tempo para isso



def role_required(*roles_permitidas):
    def decorator(fn):

        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):

            aluno_id = get_jwt_identity()
            role_ativa = get_jwt().get('role')

            with engine.connect() as con:

                query = text("""
                    SELECT estado
                    FROM Alunos
                    WHERE aluno_id = :aluno_id
                """)

                utilizador = con.execute(
                    query,
                    {'aluno_id': aluno_id}
                ).mappings().fetchone()

                if not utilizador or utilizador['estado'] != 'Ativo':
                    return jsonify({
                        'message': 'Utilizador não encontrado ou inativo'
                    }), 401

                query_role = text("""
                    SELECT 1
                    FROM Utilizador_Roles
                    WHERE aluno_id = :aluno_id
                    AND role = :role
                """)

                tem_role = con.execute(
                    query_role,
                    {
                        'aluno_id': aluno_id,
                        'role': role_ativa
                    }
                ).fetchone()

                if not tem_role or role_ativa not in roles_permitidas:
                    return jsonify({
                        'message': 'Não tens permissões para realizar esta operação.'
                    }), 403

            return fn(*args, **kwargs)

        return wrapper
    return decorator

# ##############################################################################
# ----------------------------------- ALUNOS -----------------------------------
# ##############################################################################

@app.route("/alunos", methods=["GET"])
def pagina_alunos():
    origem = request.args.get("origem")
    return render_template("alunosT.html", origem=origem)


@app.route("/api/alunos", methods=["GET"])
@jwt_required()
def get_alunos_api():

    with engine.connect() as con:
        query = text("""
            SELECT aluno_id, numero_aluno, nome_proprio, apelido, email
            FROM Alunos
            WHERE estado = 'Ativo'
            AND numero_aluno != '123'
        """)

        resultado = con.execute(query).mappings().all()

        alunos = [dict(aluno) for aluno in resultado]

        return jsonify({
            "alunos": alunos
        }), 200
    


@app.route("/adicionar_alunos", methods=["GET"])
def pagina_adicionar_aluno():
    return render_template("adicionar_alunosT.html", hoje=date.today().isoformat())


@app.route("/api/alunos", methods=["POST"])
@role_required('admin')
def adicionar_aluno_api():
    data = request.get_json(silent=True) or {}

    campos = ["numero_aluno", "nome_proprio", "apelido", "data_nascimento", "email", "telefone", "morada", "codigo_postal", "localidade", "passphrase"]

    if any(not data.get(campo) for campo in campos):
        return jsonify({"message": "Preencha todos os campos."}), 400

    numero_aluno = data.get("numero_aluno")

    if not isinstance(numero_aluno, str) or not numero_aluno.strip():
        return jsonify({"message": "Número de aluno inválido."}), 400

    if len(numero_aluno.strip()) > 20:
        return jsonify({"message": "O número de aluno não pode ultrapassar 20 caracteres."}), 400

    data["numero_aluno"] = numero_aluno.strip()

    nome = data["nome_proprio"]
    apelido = data["apelido"]

    if not isinstance(nome, str) or not nome.strip():
        return jsonify({"message": "Nome próprio inválido."}), 400

    if not isinstance(apelido, str) or not apelido.strip():
        return jsonify({"message": "Apelido inválido."}), 400

    if len(nome.strip()) > 80:
        return jsonify({"message": "O nome próprio não pode ultrapassar 80 caracteres."}), 400

    if len(apelido.strip()) > 100:
        return jsonify({"message": "O apelido não pode ultrapassar 100 caracteres."}), 400

    data["nome_proprio"] = nome.strip()
    data["apelido"] = apelido.strip()

    data_nascimento = data.get("data_nascimento")

    try:
        data_nascimento = date.fromisoformat(data_nascimento)
    except (ValueError, TypeError):
        return jsonify({"message": "Data de nascimento inválida."}), 400

    if data_nascimento < date(1900, 1, 1):
        return jsonify({"message": "A data de nascimento não pode ser anterior a 01/01/1900."}), 400

    if data_nascimento > date.today():
        return jsonify({"message": "A data de nascimento não pode ser futura."}), 400

    telefone = data.get("telefone")

    try:
        numero = phonenumbers.parse(telefone, None)

        if not phonenumbers.is_valid_number(numero):
            return jsonify({"message": "Número de telefone inválido."}), 400

        data["telefone"] = phonenumbers.format_number(
            numero,
            phonenumbers.PhoneNumberFormat.E164
        )

    except (phonenumbers.NumberParseException, TypeError):
        return jsonify({"message": "Número de telefone inválido."}), 400

    data["passphrase"] = bcrypt.generate_password_hash(data["passphrase"]).decode("utf-8")

    
    query = text("""
        INSERT INTO Alunos (
            numero_aluno, nome_proprio, apelido, data_nascimento,email, telefone, morada, codigo_postal, localidade, passphrase)
        VALUES (:numero_aluno, :nome_proprio, :apelido, :data_nascimento,:email, :telefone, :morada, :codigo_postal, :localidade, :passphrase)
    """)

    query_role = text("""
        INSERT INTO Utilizador_Roles (aluno_id, role)
        VALUES (:aluno_id, 'aluno')
    """)

    try:
        with engine.begin() as con:

            resultado = con.execute(query, data)

            aluno_id = resultado.lastrowid

            con.execute(
                query_role,
                {"aluno_id": aluno_id}
            )

        return jsonify({
            "message": "Aluno adicionado com sucesso.",
            "aluno_id": aluno_id
        }), 201

    except IntegrityError:
        return jsonify({
            "message": "Número de aluno ou email já existente."
        }), 409

@app.route("/remover_alunos", methods=["GET"])
def pagina_remover_alunos():
    return render_template("remover_alunosT.html")


@app.route("/api/alunos/role/<numero_aluno>", methods=["GET"])
@role_required('admin')
def consultar_role_aluno(numero_aluno):

    with engine.connect() as con:

        aluno = con.execute(text("""
            SELECT aluno_id, numero_aluno, nome_proprio, apelido, estado
            FROM Alunos
            WHERE numero_aluno = :numero_aluno
            AND numero_aluno != '123'
        """), {
            "numero_aluno": numero_aluno
        }).mappings().fetchone()

        if not aluno:
            return jsonify({"message": "Aluno não encontrado."}), 404

        roles = con.execute(text("""
            SELECT role
            FROM Utilizador_Roles
            WHERE aluno_id = :aluno_id
        """), {
            "aluno_id": aluno["aluno_id"]
        }).scalars().all()

    return jsonify({
        "aluno_id": aluno["aluno_id"],
        "numero_aluno": aluno["numero_aluno"],
        "nome": f'{aluno["nome_proprio"]} {aluno["apelido"]}',
        "roles": roles,
        "estado": aluno["estado"]
    }), 200


@app.route("/api/alunos/estado", methods=["PUT"])
@role_required('admin')
def alterar_estado_aluno():

    data = request.get_json(silent=True) or {}

    numero_aluno = data.get("numero_aluno")
    estado = data.get("estado")
    observacoes = data.get("observacoes")

    estados_validos = ["Ativo", "Inativo", "Transferido", "Concluido"]

    if not numero_aluno or estado not in estados_validos:
        return jsonify({"message": "Dados inválidos."}), 400

    with engine.begin() as con:

        aluno = con.execute(text("""
            SELECT A.aluno_id, A.estado
            FROM Alunos A
            WHERE A.numero_aluno = :numero_aluno
            AND A.numero_aluno != '123'
        """), {
            "numero_aluno": numero_aluno
        }).mappings().fetchone()

        if not aluno:
            return jsonify({"message": "Aluno não encontrado."}), 404

        # Impedir a desativação do último administrador ativo
        if aluno["estado"] == "Ativo" and estado != "Ativo":

            tem_role_admin = con.execute(text("""
                SELECT 1
                FROM Utilizador_Roles
                WHERE aluno_id = :aluno_id
                AND role = 'admin'
            """), {
                "aluno_id": aluno["aluno_id"]
            }).fetchone()

            if tem_role_admin:

                total_admins = con.execute(text("""
                    SELECT COUNT(*)
                    FROM Alunos A
                    JOIN Utilizador_Roles UR
                        ON UR.aluno_id = A.aluno_id
                    WHERE A.estado = 'Ativo'
                    AND UR.role = 'admin'
                """)).scalar()

                if total_admins <= 1:
                    return jsonify({
                        "message": "Não podes desativar o último administrador ativo."
                    }), 403

        con.execute(text("""
            UPDATE Alunos
            SET estado = :estado,
                observacoes = COALESCE(:observacoes, observacoes)
            WHERE numero_aluno = :numero_aluno
        """), {
            "estado": estado,
            "observacoes": observacoes or None,
            "numero_aluno": numero_aluno
        })

    return jsonify({
        "message": "Dados do aluno alterados com sucesso."
    }), 200

# ##############################################################################
# ----------------------------------- TURMAS -----------------------------------
# ##############################################################################

@app.route("/Turmas", methods=["GET"])
def pagina_turmas():
    origem = request.args.get("origem")
    return render_template("turmasT.html", origem=origem)


@app.route("/api/turmas", methods=["GET"])
@role_required('admin', 'professor')
def get_turmas_api():
    with engine.connect() as con:
        query = text("""
            SELECT turma_id, codigo, ano_letivo, limite_alunos, ativa
            FROM Turmas
            WHERE ativa = TRUE
            ORDER BY ano_letivo DESC, codigo ASC
        """)
        resultado = con.execute(query).mappings().all()
        turmas = [dict(turma) for turma in resultado]

    return jsonify({"turmas": turmas}), 200

@app.route("/adicionar_turmas", methods=["GET"])
def pagina_adicionar_turmas():
    origem = request.args.get("origem")
    return render_template("adicionar_turmasT.html", origem=origem)

@app.route("/api/turmas", methods=["POST"])
@role_required('admin', 'professor')
def adicionar_turma_api():
    data = request.get_json(silent=True) or {}

    codigo = data.get("codigo", "").strip() if isinstance(data.get("codigo"), str) else ""
    ano_letivo = data.get("ano_letivo", "")
    curso_id = data.get("curso_id") or None
    limite_alunos = data.get("limite_alunos", 30)
    ativa = data.get("ativa", True)

    if not codigo or len(codigo) > 20 or not isinstance(ano_letivo, str) or len(ano_letivo) != 9:
        return jsonify({"message": "Código ou ano letivo inválido."}), 400

    if not isinstance(limite_alunos, int) or isinstance(limite_alunos, bool) or not 1 <= limite_alunos <= 100 or not isinstance(ativa, bool):
        return jsonify({"message": "Limite de alunos ou estado inválido."}), 400

    query = text("""
        INSERT INTO Turmas (curso_id, codigo, ano_letivo, limite_alunos, ativa)
        VALUES (:curso_id, :codigo, :ano_letivo, :limite_alunos, :ativa)
    """)

    try:
        with engine.begin() as con:
            resultado = con.execute(query, {
                "curso_id": curso_id, "codigo": codigo,
                "ano_letivo": ano_letivo, "limite_alunos": limite_alunos,
                "ativa": ativa
            })

        return jsonify({"message": "Turma criada com sucesso.", "turma_id": resultado.lastrowid}), 201

    except IntegrityError:
        return jsonify({"message": "Turma já existente, opte por editá-la."}), 409



@app.route("/gerir_turmas", methods=["GET"])
def pagina_gerir_turmas():
    origem = request.args.get("origem")
    return render_template("gerir_turmasT.html", origem=origem)


@app.route("/api/turmas/<int:turma_id>", methods=["PUT"])
@role_required('admin', 'professor')
def editar_turma_api(turma_id):
    data = request.get_json(silent=True) or {}

    codigo = data.get("codigo")
    ano_letivo = data.get("ano_letivo")
    limite_alunos = data.get("limite_alunos")
    ativa = data.get("ativa")

    if not isinstance(codigo, str) or not codigo.strip() or len(codigo.strip()) > 20 or not isinstance(ano_letivo, str) or len(ano_letivo) != 9:
        return jsonify({"message": "Código ou ano letivo inválido."}), 400

    if not isinstance(limite_alunos, int) or isinstance(limite_alunos, bool) or not 1 <= limite_alunos <= 100 or not isinstance(ativa, bool):
        return jsonify({"message": "Limite de alunos ou estado inválido."}), 400

    try:
        with engine.begin() as con:
            turma = con.execute(text("""
                SELECT turma_id FROM Turmas
                WHERE turma_id = :turma_id
            """), {"turma_id": turma_id}).fetchone()

            if not turma:
                return jsonify({"message": "Turma não encontrada."}), 404

            con.execute(text("""
                UPDATE Turmas
                SET codigo = :codigo,
                    ano_letivo = :ano_letivo,
                    limite_alunos = :limite_alunos,
                    ativa = :ativa
                WHERE turma_id = :turma_id
            """), {
                "codigo": codigo.strip(),
                "ano_letivo": ano_letivo,
                "limite_alunos": limite_alunos,
                "ativa": ativa,
                "turma_id": turma_id
            })

        return jsonify({"message": "Turma atualizada com sucesso."}), 200

    except IntegrityError:
        return jsonify({"message": "Já existe uma turma com esse código e ano letivo."}), 409
    
# #####################################################################################
# ----------------------------------- TURMA - ALUNO -----------------------------------
# #####################################################################################

@app.route("/admin/turma_aluno")
def admin_gerir_alunos_turmas():
    with engine.connect() as con:
        turmas = con.execute(text("""
            SELECT turma_id, codigo, ano_letivo
            FROM Turmas
            WHERE ativa = TRUE
            ORDER BY codigo
        """)).mappings().all()

    return render_template(
        "turma_aluno.html",
        origem="admin",
        turmas=turmas
    )

@app.route("/prof/turma_aluno")
def prof_gerir_alunos_turmas():
    with engine.connect() as con:
        turmas = con.execute(text("""
            SELECT turma_id, codigo, ano_letivo
            FROM Turmas
            WHERE ativa = TRUE
            ORDER BY codigo
        """)).mappings().all()

    return render_template(
        "turma_aluno.html",
        origem="prof",
        turmas=turmas
    )

@app.route("/api/turmas/<int:turma_id>/alunos", methods=["GET"])
@role_required('admin', 'professor')
def consultar_alunos_turma(turma_id):

    with engine.connect() as con:

        turma = con.execute(text("""
            SELECT
                t.turma_id,
                t.codigo,
                t.ano_letivo,
                t.limite_alunos,
                t.ativa,
                c.nome AS curso_nome
            FROM Turmas t
            LEFT JOIN Cursos c ON t.curso_id = c.curso_id
            WHERE t.turma_id = :turma_id
        """), {"turma_id": turma_id}).mappings().fetchone()

        if not turma:
            return jsonify({"message": "Turma não encontrada."}), 404

        alunos = con.execute(text("""
            SELECT
                aluno_id,
                numero_aluno,
                nome_proprio,
                apelido,
                email
            FROM Alunos
            WHERE turma_id = :turma_id
            ORDER BY apelido, nome_proprio
        """), {"turma_id": turma_id}).mappings().all()

    return jsonify({
        "turma": dict(turma),
        "alunos": [dict(aluno) for aluno in alunos],
        "total_alunos": len(alunos)
    }), 200

@app.route("/api/turmas/<int:turma_id>/alunos", methods=["POST"])
@role_required('admin', 'professor')
def adicionar_aluno_turma(turma_id):

    data = request.get_json(silent=True) or {}
    numero_aluno = data.get("numero_aluno")

    if not isinstance(numero_aluno, str) or not numero_aluno.strip():
        return jsonify({"message": "Número de aluno inválido."}), 400

    with engine.begin() as con:

        turma = con.execute(text("""
            SELECT turma_id, limite_alunos, ativa
            FROM Turmas
            WHERE turma_id = :turma_id
        """), {"turma_id": turma_id}).mappings().fetchone()

        if not turma:
            return jsonify({"message": "Turma não encontrada."}), 404

        if not turma["ativa"]:
            return jsonify({"message": "Esta turma está inativa."}), 400

        aluno = con.execute(text("""
            SELECT A.aluno_id, A.turma_id, A.estado
            FROM Alunos A
            WHERE A.numero_aluno = :numero_aluno
            AND EXISTS (
                SELECT 1
                FROM Utilizador_Roles UR
                WHERE UR.aluno_id = A.aluno_id
                AND UR.role = 'aluno'
            )
        """), {"numero_aluno": numero_aluno.strip()}).mappings().fetchone()

        if not aluno:
            return jsonify({"message": "Aluno não encontrado."}), 404

        if aluno["estado"] != "Ativo":
            return jsonify({"message": "Só podes adicionar alunos ativos."}), 400

        if aluno["turma_id"] is not None:
            return jsonify({"message": "Este aluno já pertence a uma turma."}), 409

        total_alunos = con.execute(text("""
            SELECT COUNT(*)
            FROM Alunos
            WHERE turma_id = :turma_id
        """), {"turma_id": turma_id}).scalar()

        if total_alunos >= turma["limite_alunos"]:
            return jsonify({"message": "A turma já atingiu o limite de alunos."}), 409

        con.execute(text("""
            UPDATE Alunos
            SET turma_id = :turma_id
            WHERE aluno_id = :aluno_id
        """), {
            "turma_id": turma_id,
            "aluno_id": aluno["aluno_id"]
        })

    return jsonify({"message": "Aluno adicionado à turma com sucesso."}), 200

@app.route("/api/turmas/<int:turma_id>/alunos/<int:aluno_id>", methods=["DELETE"])
@role_required('admin', 'professor')
def remover_aluno_turma(turma_id, aluno_id):

    with engine.begin() as con:

        aluno = con.execute(text("""
            SELECT aluno_id
            FROM Alunos
            WHERE aluno_id = :aluno_id
            AND turma_id = :turma_id
        """), {
            "aluno_id": aluno_id,
            "turma_id": turma_id
        }).fetchone()

        if not aluno:
            return jsonify({
                "message": "Aluno não encontrado nesta turma."
            }), 404

        con.execute(text("""
            UPDATE Alunos
            SET turma_id = NULL
            WHERE aluno_id = :aluno_id
        """), {"aluno_id": aluno_id})

    return jsonify({"message": "Aluno retirado da turma com sucesso."}), 200

# ##############################################################################
# ----------------------------------- LOGIN -----------------------------------
# ##############################################################################

@app.route('/login-page', methods=['GET'])
def login_page():
    return render_template('loginT.html')

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or request.form

    numero_aluno = data.get('numero_aluno')
    passphrase = data.get('passphrase')

    if not numero_aluno or not passphrase:
        return jsonify({'message': 'Preencha todos os campos'}), 400

    with engine.connect() as con:

        query = text("""
            SELECT aluno_id, numero_aluno, passphrase, estado
            FROM Alunos
            WHERE numero_aluno = :numero_aluno
        """)

        aluno = con.execute(
            query,
            {'numero_aluno': numero_aluno}
        ).mappings().fetchone()

        if not aluno or aluno['estado'] != 'Ativo':
            return jsonify({'message': 'Credenciais inválidas'}), 401

        if not bcrypt.check_password_hash(aluno['passphrase'], passphrase):
            return jsonify({'message': 'Credenciais inválidas'}), 401

        query_roles = text("""
            SELECT role
            FROM Utilizador_Roles
            WHERE aluno_id = :aluno_id
        """)

        roles = con.execute(
            query_roles,
            {'aluno_id': aluno['aluno_id']}
        ).scalars().all()

        if not roles:
            return jsonify({
                'message': 'Esta conta não tem nenhuma role atribuída.'
            }), 403

        if len(roles) == 1:

            role = roles[0]

            access_token = create_access_token(
                identity=str(aluno['aluno_id']),
                additional_claims={'role': role}
            )

            return jsonify({
                'access_token': access_token,
                'aluno_id': aluno['aluno_id'],
                'numero_aluno': aluno['numero_aluno'],
                'role': role
            }), 200

        selection_token = create_access_token(
            identity=str(aluno['aluno_id']),
            additional_claims={'role_selection': True}
        )

        return jsonify({
            'requires_role_selection': True,
            'selection_token': selection_token,
            'aluno_id': aluno['aluno_id'],
            'numero_aluno': aluno['numero_aluno'],
            'roles': roles
        }), 200

# ##############################################################################
# ----------------------------------- ROLES ------------------------------------
# ##############################################################################

@app.route('/escolher-role', methods=['GET'])
def escolher_role_page():
    return render_template('escolher_roleT.html')

@app.route('/login/selecionar-role', methods=['POST'])
@jwt_required()
def selecionar_role():

    claims = get_jwt()

    if claims.get('role_selection') is not True:
        return jsonify({
            'message': 'Token de seleção inválido.'
        }), 401

    aluno_id = get_jwt_identity()

    data = request.get_json(silent=True) or {}
    role = data.get('role')

    if role not in ('admin', 'professor', 'aluno'):
        return jsonify({
            'message': 'Role inválida.'
        }), 400

    with engine.connect() as con:

        query = text("""
            SELECT A.estado
            FROM Alunos A
            JOIN Utilizador_Roles UR
                ON UR.aluno_id = A.aluno_id
            WHERE A.aluno_id = :aluno_id
            AND UR.role = :role
        """)

        utilizador = con.execute(
            query,
            {
                'aluno_id': aluno_id,
                'role': role
            }
        ).mappings().fetchone()

        if not utilizador or utilizador['estado'] != 'Ativo':
            return jsonify({
                'message': 'Não tens autorização para utilizar esta role.'
            }), 403

    access_token = create_access_token(
        identity=str(aluno_id),
        additional_claims={'role': role}
    )

    return jsonify({
        'access_token': access_token,
        'aluno_id': aluno_id,
        'role': role
    }), 200

@app.route("/api/alunos/<int:aluno_id>/roles", methods=["GET"])
@role_required('admin')
def consultar_roles_aluno(aluno_id):

    query = text("""
        SELECT role
        FROM Utilizador_Roles
        WHERE aluno_id = :aluno_id
    """)

    with engine.connect() as con:
        roles = con.execute(
            query,
            {"aluno_id": aluno_id}
        ).scalars().all()

    return jsonify({"roles": roles}), 200

@app.route("/api/alunos/<int:aluno_id>/roles", methods=["PUT"])
@role_required('admin')
def atualizar_roles_aluno(aluno_id):

    data = request.get_json(silent=True) or {}
    roles = data.get("roles")

    roles_validas = {"admin", "professor", "aluno"}

    if not isinstance(roles, list):
        return jsonify({"message": "Lista de roles inválida."}), 400

    if not all(isinstance(role, str) for role in roles):
        return jsonify({"message": "Lista de roles inválida."}), 400

    if not roles:
        return jsonify({
            "message": "O utilizador tem de ter pelo menos uma role."
        }), 400

    if len(roles) != len(set(roles)):
        return jsonify({"message": "Existem roles repetidas."}), 400

    if not set(roles).issubset(roles_validas):
        return jsonify({
            "message": "Uma ou mais roles são inválidas."
        }), 400

    try:
        with engine.begin() as con:

            utilizador = con.execute(text("""
                SELECT aluno_id, estado
                FROM Alunos
                WHERE aluno_id = :aluno_id
            """), {
                "aluno_id": aluno_id
            }).mappings().fetchone()

            if not utilizador:
                return jsonify({
                    "message": "Utilizador não encontrado."
                }), 404

            roles_atuais = con.execute(text("""
                SELECT role
                FROM Utilizador_Roles
                WHERE aluno_id = :aluno_id
            """), {
                "aluno_id": aluno_id
            }).scalars().all()

            # Impedir que o último administrador ativo perca essa role
            if (
                utilizador["estado"] == "Ativo"
                and "admin" in roles_atuais
                and "admin" not in roles
            ):

                total_admins = con.execute(text("""
                    SELECT COUNT(*)
                    FROM Alunos A
                    JOIN Utilizador_Roles UR
                        ON UR.aluno_id = A.aluno_id
                    WHERE A.estado = 'Ativo'
                    AND UR.role = 'admin'
                """)).scalar()

                if total_admins <= 1:
                    return jsonify({
                        "message": "Não podes remover a role do último administrador ativo."
                    }), 403

            con.execute(text("""
                DELETE FROM Utilizador_Roles
                WHERE aluno_id = :aluno_id
            """), {
                "aluno_id": aluno_id
            })

            for role in roles:
                con.execute(text("""
                    INSERT INTO Utilizador_Roles (aluno_id, role)
                    VALUES (:aluno_id, :role)
                """), {
                    "aluno_id": aluno_id,
                    "role": role
                })

        return jsonify({
            "message": "Roles atualizadas com sucesso.",
            "roles": roles
        }), 200

    except IntegrityError:
        return jsonify({
            "message": "Não foi possível atualizar as roles."
        }), 409
    
# ##############################################################################
# ----------------------------------- Prof ------------------------------------
# ##############################################################################

@app.route("/api/prof", methods=["GET"])
@role_required('professor')
def verificar_prof():
    return jsonify({"message": "Acesso autorizado"}), 200

@app.route("/prof", methods=["GET"])
def pagina_prof():
    with engine.connect() as con:
        turmas = con.execute(text("""
            SELECT turma_id, codigo, ano_letivo
            FROM Turmas
            WHERE ativa = TRUE
            ORDER BY codigo
        """)).mappings().all()

    return render_template("profT.html", turmas=turmas)

# ##############################################################################
# ----------------------------------- Admin -----------------------------------
# ##############################################################################

@app.route("/api/admin", methods=["GET"])
@role_required('admin')
def verificar_admin():
    return jsonify({"message": "Acesso autorizado"}), 200

@app.route("/admin", methods=["GET"])
def pagina_admin():
    with engine.connect() as con:
            turmas = con.execute(text("""
                SELECT turma_id, codigo, ano_letivo
                FROM Turmas
                WHERE ativa = TRUE
                ORDER BY codigo
            """)).mappings().all()

    return render_template("adminT.html", turmas=turmas)

@app.route('/')
def root():
    return render_template('indexT.html')