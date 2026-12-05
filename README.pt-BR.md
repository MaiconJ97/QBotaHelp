# QBotaHelp

[Español](README.md) | [English](README.en.md) | Português (Brasil)

QBotaHelp é a adaptação para QGIS do BotaHelp, projeto de Maicon Marcarini para AutoCAD e Civil 3D. [Repositório original do BotaHelp no GitHub](https://github.com/MaiconJ97/BotaHelp)

Marque as passadas e as cabeceiras no mapa. O QBotaHelp traça um percurso editável para a máquina. No modo BOTA, o complemento também calcula a cobertura na região das manobras.

## Manobras

| Modo | O que gera |
| --- | --- |
| **Simples** | Giros tangentes sobre a cabeceira, respeitando o raio mínimo de giro e os raios de concordância do perfil da máquina. |
| **BOTA · Buscar cobertura total** | Busca cobrir toda a área de cada manobra. Testa primeiro o BOTAFILLET e usa o BOTA3 quando necessário. O resultado mostra as falhas de cobertura restantes. |
| **Laço** | Desloca o giro para um lado e faz a ligação tangente com as passadas. Em **Sobre a cabeceira**, posiciona o círculo primeiro e ajusta cada conexão separadamente. Você pode definir a abertura ao entrar e ao sair da cabeceira ou partir das extremidades das passadas. |

Use **Conexão manual** para ligar uma única passada à cabeceira com BOTAFILLET ou BOTA3. Em **Preferências**, você pode salvar perfis separados com os raios, a largura de trabalho e a distância máxima entre vértices de cada máquina.

### Perfis de máquina incluídos

| Perfil | Largura de trabalho | Distância mínima entre vértices do BOTA3 |
| --- | --- | --- |
| PV John Deere 36,576M | 36,567 m | 0,7 m |
| PV CaseIH 30M | 30 m | 1 m |

Nos dois perfis, o raio mínimo de giro é de 10 m. O BOTA3 usa uma margem de segurança de 0,150 m na linha guia e raios de concordância de 10 a 60 m. O arco principal tem raio de 10 m na entrada da cabeceira e de 10 a 18 m na saída. A distância máxima entre vértices é de 1,5 m. No BOTA3, a distância mínima vale quando há espaço entre as tangências.

## Instalação

Requer **QGIS 4.2 ou posterior**. O complemento foi testado no QGIS 4.2.3 para Windows.

1. Baixe `QBotaHelp-<versão>.zip` na seção **Releases** do GitHub.
2. No gerenciador de complementos do QGIS, selecione **Instalar a partir de ZIP**.
3. Selecione o arquivo ZIP e abra **Vetor → QBotaHelp → QBotaHelp**.

No painel do QBotaHelp, clique na bandeira em **Preferencias** e selecione **Português (Brasil)**. O complemento guarda o idioma no seu perfil do QGIS.

## Gerar um percurso

1. Abra um projeto com linhas de passada e cabeceiras. Use um sistema de referência de coordenadas (SRC) projetado em metros. Você pode selecionar as linhas em qualquer camada vetorial de linhas, independentemente do nome.
2. Clique em **Selecionar cabeceiras** e selecione as linhas onde a máquina pode realizar as manobras.
3. Clique em **Selecionar passadas** e selecione as linhas na ordem de trabalho. Arraste o mouse sobre várias passadas para selecioná-las de uma vez. Se a máquina precisar percorrer a mesma passada novamente, selecione a linha mais uma vez.
4. Confira a numeração das passadas e o sentido de trabalho proposto. Use **Marcar início** para escolher a extremidade inicial.
5. Escolha o perfil da máquina e o modo de manobra. Clique em **Gerar percurso**.

Em **Ajustar conexões**, você pode definir o raio de entrada e o de saída da cabeceira para a manobra selecionada. No BOTAFILLET, o valor é o raio da conexão. No BOTA3, é o raio do arco principal, e a concordância tem um campo próprio.

O QGIS agrupa o percurso editável, as passadas numeradas e as manobras em camadas temporárias. Se faltar uma cabeceira em comum ou a manobra não couber, o QBotaHelp registra o motivo em **Transições pendentes** e continua na próxima passada. Para guardar as camadas, exporte-as para um GeoPackage.

## Desenvolvimento

Consulte a documentação técnica em espanhol para conhecer a estrutura do código, os testes com o Python do QGIS e o formato do ZIP de instalação. [Documentação técnica](agent.md)

## Licença

O QBotaHelp é distribuído sob a licença MIT. [Licença do QBotaHelp](LICENSE)

O QBotaHelp adapta os métodos BOTAFILLET e BOTA3 do BotaHelp. O pacote inclui o aviso MIT do projeto original. [Aviso de licença do BotaHelp](qbotahelp/BOTAHELP-LICENSE.txt)
