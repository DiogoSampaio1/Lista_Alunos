document.addEventListener("DOMContentLoaded", async function() {

    const formulario = document.getElementById("removerAlunoForm");
    const mensagem = document.getElementById("mensagem");
    const conteudo = document.getElementById("conteudoRemover");
    const token = sessionStorage.getItem("access_token");

    const numeroAluno = document.getElementById("numero_aluno");

    const infoAluno = document.getElementById("infoAluno");
    const nomeAluno = document.getElementById("nomeAluno");
    const estadoAtual = document.getElementById("estadoAtual");
    const rolesAtuais = document.getElementById("rolesAtuais");

    const estado = document.getElementById("estado");
    const observacoes = document.getElementById("observacoes");

    const checkboxesRoles = document.querySelectorAll(
        'input[name="roles"]'
    );

    let alunoSelecionado = null;
    let timeoutPesquisa = null;

    const nomesRoles = {
        aluno: "Aluno",
        professor: "Professor",
        admin: "Administrador"
    };

    // Verificar permissões
    if (!token || sessionStorage.getItem("role") !== "admin") {
        mensagem.textContent = "Não tens autorização para aceder a esta página.";
        return;
    }

    try {

        const resposta = await fetch("/api/admin", {
            headers: {
                "Authorization": `Bearer ${token}`
            }
        });

        if (resposta.status === 401 || resposta.status === 422) {
            sessionStorage.clear();
            window.location.replace("/login-page");
            return;
        }

        if (!resposta.ok) {
            mensagem.textContent = "Apenas administradores podem aceder.";
            return;
        }

        if (!formulario || !conteudo) {
            mensagem.textContent = "Erro ao carregar o formulário.";
            return;
        }

        conteudo.style.display = "block";

    } catch (erro) {
        mensagem.textContent = "Não foi possível verificar as permissões.";
        return;
    }

    // Limpar informação do utilizador
    function limparInformacao() {

        alunoSelecionado = null;

        infoAluno.style.display = "none";

        nomeAluno.textContent = "";
        estadoAtual.textContent = "";
        rolesAtuais.textContent = "";

        estado.value = "";
        observacoes.value = "";

        checkboxesRoles.forEach(function(checkbox) {
            checkbox.checked = false;
        });
    }

    // Pesquisar utilizador
    numeroAluno.addEventListener("input", function() {

        clearTimeout(timeoutPesquisa);
        limparInformacao();

        mensagem.textContent = "";

        const numero = numeroAluno.value.trim();

        if (!numero) {
            return;
        }

        timeoutPesquisa = setTimeout(async function() {

            try {

                const resposta = await fetch(
                    `/api/alunos/role/${encodeURIComponent(numero)}`,
                    {
                        headers: {
                            "Authorization": `Bearer ${token}`
                        }
                    }
                );

                if (resposta.status === 401 || resposta.status === 422) {
                    sessionStorage.clear();
                    window.location.replace("/login-page");
                    return;
                }

                const dados = await resposta.json();

                if (!resposta.ok) {
                    mensagem.textContent = dados.message || "Utilizador não encontrado.";
                    return;
                }

                alunoSelecionado = dados;

                nomeAluno.textContent = dados.nome;
                estadoAtual.textContent = dados.estado;
                rolesAtuais.textContent = dados.roles
                    .map(role => nomesRoles[role] || role)
                    .join(", ");

                // Marcar as roles atuais
                checkboxesRoles.forEach(function(checkbox) {
                    checkbox.checked = dados.roles.includes(checkbox.value);
                });

                estado.value = dados.estado;

                infoAluno.style.display = "block";

                mensagem.textContent = "";

            } catch (erro) {

                mensagem.textContent = "Não foi possível contactar o servidor.";
                limparInformacao();

            }

        }, 400);

    });

    // Guardar alterações
    formulario.addEventListener("submit", async function(event) {

        event.preventDefault();

        if (!alunoSelecionado) {
            mensagem.textContent = "Procura primeiro um utilizador válido.";
            return;
        }

        // Obter roles selecionadas
        const rolesSelecionadas = Array.from(checkboxesRoles)
            .filter(checkbox => checkbox.checked)
            .map(checkbox => checkbox.value);

        if (rolesSelecionadas.length === 0) {
            mensagem.textContent = "O utilizador tem de ter pelo menos uma role.";
            return;
        }

        const aluno = {
            numero_aluno: numeroAluno.value.trim(),
            estado: estado.value,
            observacoes: observacoes.value.trim()
        };

        try {

            // Atualizar estado e observações
            const respostaEstado = await fetch("/api/alunos/estado", {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${token}`
                },
                body: JSON.stringify(aluno)
            });

            const dadosEstado = await respostaEstado.json();

            if (respostaEstado.status === 401 || respostaEstado.status === 422) {
                sessionStorage.clear();
                window.location.replace("/login-page");
                return;
            }

            if (!respostaEstado.ok) {
                mensagem.textContent = dadosEstado.message || "Erro ao atualizar os dados.";
                return;
            }

            // Atualizar roles
            const respostaRoles = await fetch(
                `/api/alunos/${alunoSelecionado.aluno_id}/roles`,
                {
                    method: "PUT",
                    headers: {
                        "Content-Type": "application/json",
                        "Authorization": `Bearer ${token}`
                    },
                    body: JSON.stringify({
                        roles: rolesSelecionadas
                    })
                }
            );

            const dadosRoles = await respostaRoles.json();

            if (respostaRoles.status === 401 || respostaRoles.status === 422) {
                sessionStorage.clear();
                window.location.replace("/login-page");
                return;
            }

            if (!respostaRoles.ok) {
                mensagem.textContent = dadosRoles.message || "Erro ao atualizar as roles.";
                return;
            }

            mensagem.textContent = "Dados do utilizador atualizados com sucesso.";

            // Atualizar informação apresentada
            alunoSelecionado.estado = aluno.estado;
            alunoSelecionado.roles = rolesSelecionadas;

            estadoAtual.textContent = aluno.estado;

            rolesAtuais.textContent = rolesSelecionadas
                .map(role => nomesRoles[role] || role)
                .join(", ");

            // Limpar formulário após sucesso
            formulario.reset();
            limparInformacao();

        } catch (erro) {
            mensagem.textContent = "Não foi possível contactar o servidor.";
            console.error(erro);
        }

    });

});