# QBotaHelp

[Español](README.md) | [English](README.en.md) | Português (Brasil)

QBotaHelp é a adaptação para QGIS do BotaHelp, projeto para AutoCAD e Civil 3D. [Repositório original do BotaHelp no GitHub](https://github.com/MaiconJ97/BotaHelp)

Marque as passadas e as cabeceiras no mapa. O QBotaHelp traça um percurso editável para a máquina. No modo BOTA, o complemento também calcula a cobertura na região das manobras.

## Manobras

| Modo                              | O que gera                                                                                                                                                                          |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Simples**                       | Giros tangentes sobre a cabeceira, respeitando o raio mínimo de giro e os raios de concordância do perfil da máquina. Se não couber, pode usar o U ou o laço. |
| **BOTA · Buscar cobertura total** | Busca cobrir toda a área de cada manobra. Testa primeiro o BOTAFILLET e usa o BOTA3 quando necessário. O resultado mostra as falhas de cobertura restantes.                         |
| **Laço-Lâmpada**                  | Desloca o giro para um lado e faz a ligação tangente com as passadas. Você pode ajustar a abertura de cada lado e apoiar o laço na cabeceira ou partir das extremidades das linhas. Em **Avançado → Forma da manobra**, escolha o U, o laço ou a opção automática, que usa o U quando ele cabe entre as passadas. Também é possível adicionar uma reta antes e depois da manobra para alinhar a semeadora. Sobre a cabeceira, busca o menor recuo possível, e o U entra tangente à cabeceira e segue o traçado dela. |

Use **Conexão manual** para ligar uma única passada à cabeceira com **Manobra simples** (`BOTAFILLET`) ou **BOTA** (`BOTA3`). Em **Preferências**, você pode salvar perfis separados com os raios, a largura de trabalho e a distância máxima entre vértices de cada máquina.

### Perfis de máquina incluídos

| Perfil | Largura de trabalho | Distância mín. entre vértices | Distância máx. no arco principal do BOTA3 |
| --- | --- | --- | --- |
| PV John Deere 36,576M | 36,576 m | 0,5 m | 0,7 m |
| PV John Deere 30M | 30 m | 0,5 m | 0,7 m |
| PV CaseIH 30M | 30 m | 0,8 m | 1,1 m |

Nos três perfis, o raio mínimo de giro e o raio do arco principal do BOTA3 são de 10 m. A margem inicial da linha guia é de 0,150 m e os raios de concordância vão de 10 a 30 m. A distância máxima geral entre vértices é de 1,5 m. O BOTA3 aplica a distância mínima onde há espaço entre as tangências.

## Instalação

Requer **QGIS 4.2 ou posterior**. O complemento foi testado no QGIS 4.2.3 para Windows.

1. Baixe `QBotaHelp-<versão>.zip` na seção **Releases** do GitHub.
2. No gerenciador de complementos do QGIS, selecione **Instalar a partir de ZIP**.
3. Selecione o arquivo ZIP e abra **Vetor → QBotaHelp → QBotaHelp**.

No painel do QBotaHelp, clique na bandeira em **Preferencias** e selecione **Português (Brasil)**. O complemento guarda o idioma no seu perfil do QGIS.

## Gerar um percurso

1. Abra um projeto com linhas de passada e cabeceiras. Use um sistema de referência de coordenadas (SRC) projetado em metros. Você pode selecionar as linhas em qualquer camada vetorial de linhas, independentemente do nome.
2. Clique em **Selecionar cabeceiras** e selecione as linhas onde a máquina pode realizar as manobras. Cada cabeceira deve ser uma linha aberta.
3. Clique em **Selecionar passadas** e selecione as linhas na ordem de trabalho. Arraste o mouse sobre várias passadas para selecioná-las de uma vez. Se a máquina precisar percorrer a mesma passada novamente, selecione a linha mais uma vez.
4. Confira a numeração das passadas e o sentido de trabalho proposto. Use **Marcar início** para escolher a extremidade inicial.
5. Escolha o perfil da máquina e o modo de manobra. Clique em **Gerar percurso**.

O QGIS agrupa o percurso editável, as passadas numeradas e as manobras em camadas temporárias. Se faltar uma cabeceira em comum ou a manobra não couber, o QBotaHelp registra o motivo em **Transições pendentes** e continua na próxima passada. Para guardar as camadas, exporte-as para um GeoPackage.

## Desenvolvimento

Consulte a documentação técnica em espanhol para conhecer a estrutura do código, os testes com o Python do QGIS e o formato do ZIP de instalação. [Documentação técnica](agent.md)

## Licença

O QBotaHelp é distribuído sob a licença MIT. [Licença do QBotaHelp](LICENSE)

Os métodos `BOTAFILLET` e `BOTA3` vêm do BotaHelp, o projeto original para AutoCAD e Civil 3D. Nas opções de conexão do QBotaHelp, eles aparecem como **Manobra simples** e **BOTA**. O pacote inclui o aviso MIT do projeto original. [Aviso de licença do BotaHelp](qbotahelp/BOTAHELP-LICENSE.txt)
