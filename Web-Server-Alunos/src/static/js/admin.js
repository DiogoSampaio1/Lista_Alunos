document.addEventListener("DOMContentLoaded", async function() {
    const token = sessionStorage.getItem("access_token");
    const role = sessionStorage.getItem("role");
    const mensagem = document.getElementById("mensagemAdmin");

    if (!token || role !== "admin") {
        if (mensagem) {
            mensagem.textContent = "Não tens autorização para aceder a esta página.";
        }
        return;
    }

    try {
        const resposta = await fetch("/api/admin", {
            headers: {
                "Authorization": `Bearer ${token}`
            }
        });

        if (!resposta.ok) {
            if (mensagem) {
                mensagem.textContent = "Sessão inválida ou sem permissões.";
            }
            return;
        }

        document.getElementById("conteudoAdmin").style.display = "block";

    } catch (erro) {
        if (mensagem) {
            mensagem.textContent = "Não foi possível contactar o servidor.";
        }
    }
});