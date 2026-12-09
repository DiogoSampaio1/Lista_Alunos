document.addEventListener("DOMContentLoaded", () => {

    const rolesContainer = document.getElementById("roles");
    const mensagem = document.getElementById("mensagem");

    const selectionToken = sessionStorage.getItem("selection_token");
    const numeroAluno = sessionStorage.getItem("numero_aluno");

    if (!selectionToken) {
        window.location.href = "/login-page";
        return;
    }

    // Roles disponíveis recebidas durante o login
    const roles = JSON.parse(sessionStorage.getItem("roles") || "[]");

    if (roles.length === 0) {
        mensagem.textContent = "Não existem perfis disponíveis.";
        return;
    }

    const nomesRoles = {
        admin: "Administrador",
        professor: "Professor",
        aluno: "Aluno"
    };

    roles.forEach(role => {

        const botao = document.createElement("button");

        botao.textContent = nomesRoles[role] || role;

        botao.addEventListener("click", async () => {

            mensagem.textContent = "A entrar...";

            try {

                const resposta = await fetch("/login/selecionar-role", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "Authorization": `Bearer ${selectionToken}`
                    },
                    body: JSON.stringify({
                        role: role
                    })
                });

                const resultado = await resposta.json();

                if (!resposta.ok) {
                    mensagem.textContent = resultado.message || "Não foi possível entrar.";
                    return;
                }

                sessionStorage.setItem("access_token", resultado.access_token);
                sessionStorage.setItem("aluno_id", resultado.aluno_id);
                sessionStorage.setItem("role", resultado.role);

                sessionStorage.removeItem("selection_token");
                sessionStorage.removeItem("roles");

                if (resultado.role === "admin") {
                    window.location.href = "/";
                } else if (resultado.role === "professor") {
                    window.location.href = "/";
                } else {
                    window.location.href = "/";
                }

            } catch (erro) {
                mensagem.textContent = "Erro ao contactar o servidor.";
                console.error(erro);
            }

        });

        rolesContainer.appendChild(botao);
    });

});