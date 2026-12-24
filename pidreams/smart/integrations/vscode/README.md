# Smart PI para VS Code

**Copiloto local do PI dreams dentro do VS Code.** Peça algo sobre o projeto aberto e acompanhe ao vivo:
o plano, cada arquivo que o Smart PI lê ou edita, a saída dos testes e a resposta final, com tabelas, links e o
próximo passo. Tudo roda no seu PC, com o modelo local do PI dreams. Nenhum código sai da sua máquina.

<img src="media/painel.png" alt="Painel do Smart PI corrigindo um bug: plano, atividade e resposta" width="420">

## O que ele faz

- **Planeja e executa sozinho.** Lê os arquivos, edita trechos exatos, roda Python e confere o resultado antes de
  responder.
- **Mostra o trabalho.** O plano aparece com passos feitos e em andamento, e cada ação vira uma linha da atividade.
  Clique no nome de um arquivo para abri-lo.
- **Abre o que muda.** Cada arquivo criado ou editado abre no editor para você acompanhar (dá para desligar).
- **Desfaz com um clique.** Antes de mexer em qualquer coisa, o PI guarda um ponto de restauração. O botão ↺ volta
  os arquivos como estavam antes do último pedido.

## Como usar

| Onde | Como |
|---|---|
| Painel lateral | Clique no ícone π na barra de atividades, escreva e tecle **Enter** |
| Qualquer lugar | **Ctrl+Alt+P** abre uma caixa para o pedido |
| Trecho de código | Selecione, clique com o botão direito e escolha **Smart PI: Pedir sobre a seleção** |
| Parar | O botão de enviar vira **■** enquanto ele trabalha |

## Requisitos

- **PI dreams aberto neste PC.** A extensão conversa só com o PI dreams local (`127.0.0.1`), usando uma senha que ele
  troca a cada vez que abre. Sem o PI dreams instalado, o painel fica em "PI dreams fechado".
- Instale pelo próprio PI dreams: aba **Smart PI → Conectar → Instalar o painel do Smart PI no VS Code**.

## Configurações

| Configuração | Padrão | O que faz |
|---|---|---|
| `smartPi.abrirArquivosMudados` | ligado | Abre no editor cada arquivo que o Smart PI cria ou edita |

## Privacidade

Nada é enviado para a internet pela extensão. Os pedidos vão para o PI dreams no seu computador, e páginas da web
são recusadas pela ponte local mesmo que tentem.

Licença MIT.
