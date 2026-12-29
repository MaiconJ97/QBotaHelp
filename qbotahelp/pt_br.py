"""Brazilian Portuguese translations of QBotaHelp's Spanish interface."""

TRANSLATIONS = {
    # Parameter diagrams
    "Ayuda de parámetros": "Ajuda dos parâmetros",
    "Esquema de parámetros": "Esquema dos parâmetros",
    "Esquema de parámetros · {tab}": "Esquema dos parâmetros · {tab}",
    "Esquema fuera de escala. Las distancias se miden en metros.":
        "Esquema fora de escala. As distâncias são medidas em metros.",
    "Cerrar": "Fechar",
    "Pasada": "Passada",
    "Pasada de salida": "Passada de saída",
    "Pasada de entrada": "Passada de entrada",
    "Cabecera": "Cabeceira",
    "Desfase de la línea guía": "Deslocamento da linha guia",
    "Mitad del ancho de trabajo": "Metade da largura de trabalho",
    "Ángulo": "Ângulo",
    "Es el menor radio de giro que admite la máquina.":
        "É o menor raio de giro que a máquina consegue fazer.",
    "Mide el ancho completo de la franja de trabajo, de borde a borde.":
        "Mede a largura total da faixa de trabalho, de uma borda à outra.",
    "Limita la longitud de los segmentos rectos entre puntos consecutivos del recorrido.":
        "Limita o comprimento dos segmentos retos entre pontos consecutivos do percurso.",
    "Se aplica en BOTA3 y al verificar toda la maniobra, según el espacio disponible. Con cero, se usa solo el máximo.":
        "Aplica-se no BOTA3 e na verificação de toda a manobra, conforme o espaço disponível. Com zero, vale só o máximo.",
    "Permite reconocer el extremo de una pasada como conectado a una cabecera cercana.":
        "Permite considerar a extremidade de uma passada conectada a uma cabeceira próxima.",
    "Fija el radio del arco principal, tangente a la cabecera.":
        "Define o raio do arco principal, tangente à cabeceira.",
    "Limita la longitud del segmento recto entre dos vértices consecutivos de este arco. "
    "Un máximo menor puede añadir puntos a la curva. Con cero, se usa el máximo compartido.":
        "Limita o comprimento do segmento reto entre dois vértices consecutivos deste arco. "
        "Um limite menor pode acrescentar pontos à curva. Com zero, vale o máximo geral.",
    "Delimitan los radios que BOTA3 prueba para unir la recta intermedia con la pasada.":
        "Delimitam os raios que o BOTA3 testa para ligar a reta intermediária à passada.",
    "Es el margen inicial que se suma a la mitad del ancho de trabajo para desplazar la guía.":
        "É a margem inicial somada à metade da largura de trabalho para deslocar a guia.",
    "Limita los márgenes que se prueban si queda un giro pendiente o un hueco de cobertura. Cero desactiva el rango.":
        "Limita as margens testadas se uma manobra ficar pendente ou houver uma falha de cobertura. Zero desativa a faixa.",
    "El rango se aplica al ángulo interior entre los tramos de cabecera y de pasada que se conservan en el recorrido. "
    "Incluye el ángulo inicial y excluye el final, salvo 180°.":
        "A faixa se aplica ao ângulo interno entre os trechos da cabeceira e da passada que o percurso mantém. "
        "Inclui o ângulo inicial e exclui o final, exceto 180°.",
    "Es el radio del arco tangente que se prueba para ese rango de ángulos.":
        "É o raio do arco tangente testado para essa faixa de ângulos.",
    "Limita la separación entre puntos consecutivos del arco. Con cero, se usa el máximo compartido.":
        "Limita o espaçamento entre pontos consecutivos do arco. Com zero, vale o máximo geral.",

    # Panel and controls
    "Idioma": "Idioma",
    "Cambiar idioma": "Alterar idioma",
    "Preferencias": "Preferências",
    "Máquina": "Máquina",
    "Configurar parámetros": "Configurar parâmetros",
    "Crear perfiles y ajustar sus radios, ancho de trabajo y vértices.":
        "Crie perfis e ajuste os raios, a largura de trabalho e o espaçamento entre vértices.",
    "Maniobras": "Manobras",
    "Simple": "Simples",
    "U": "U",
    "Sigue la cabecera": "Segue a cabeceira",
    "El giro no cabe aunque se recorten mucho las pasadas":
        "A manobra não cabe mesmo com um recuo grande das passadas",
    "El borde es casi paralelo a las pasadas":
        "A borda é quase paralela às passadas",
    "El giro cruza una de las dos pasadas": "A manobra cruza uma das duas passadas",
    "El giro cruza otra cabecera seleccionada":
        "A manobra cruza outra cabeceira selecionada",
    "Marca una cabecera que una los extremos de las dos pasadas, o une las cabeceras en la esquina.":
        "Marque uma cabeceira que ligue as extremidades das duas passadas ou una as cabeceiras no canto.",
    "Deja seleccionada una sola cabecera entre las dos pasadas.":
        "Deixe selecionada só uma cabeceira entre as duas passadas.",
    "Cambia el orden de las pasadas o resuelve este giro con QBotaHelp manual.":
        "Mude a ordem das passadas ou resolva esta manobra com Conexão manual.",
    "Une las cabeceras en la esquina o resuelve este giro con QBotaHelp manual.":
        "Una as cabeceiras no canto ou resolva esta manobra com Conexão manual.",
    "Salta pasadas o elige la forma de giro Automática.":
        "Pule passadas ou escolha a forma da manobra Automática.",
    "Suaviza la cabecera en este punto o aumenta la tolerancia.":
        "Suavize a cabeceira neste ponto ou aumente a tolerância.",
    "Cambia el ajuste de este empalme o vuelve a Automático.":
        "Mude o ajuste desta conexão ou volte para Automático.",
    "Amplía el límite de circulación o reduce el radio de giro.":
        "Amplie o limite de circulação ou reduza o raio de giro.",
    "La pasada es demasiado corta para los dos giros. Cambia el orden o quítala.":
        "A passada é curta demais para as duas manobras. Mude a ordem ou remova-a.",
    "Salta pasadas para separarlas, reduce el radio de giro o usa QBotaHelp manual.":
        "Pule passadas para separá-las, reduza o raio de giro ou use Conexão manual.",
    "Intentos: {attempts}.":
        "Tentativas: {attempts}.",
    "Separación entre pasadas: {separation:.1f} m. Desfase entre sus extremos: {offset:.1f} m. Ángulo con el borde: {angle:.0f}°.":
        "Distância entre passadas: {separation:.1f} m. Defasagem entre as extremidades: {offset:.1f} m. Ângulo com a borda: {angle:.0f}°.",
    "Simple y la U necesitan al menos {required:.1f} m entre pasadas.":
        "Simples e o U precisam de pelo menos {required:.1f} m entre passadas.",
    "{context} · Salto {first} → {last} pendiente en X {x:.2f}, Y {y:.2f} ({crs}). Motivo: {reason}. {detail}":
        "{context} · Transição {first} → {last} pendente em X {x:.2f}, Y {y:.2f} ({crs}). Motivo: {reason}. {detail}",
    "{context} · Salto {first} → {last}: el giro cabe con un recorte largo, de {departure:.1f} m en la pasada {first} y {arrival:.1f} m en la pasada {last}.":
        "{context} · Transição {first} → {last}: a manobra cabe com um recuo longo, de {departure:.1f} m na passada {first} e {arrival:.1f} m na passada {last}.",
    "Recortes largos":
        "Recuos longos",
    "Usar U o lazo si no cabe":
        "Usar U ou laço se não couber",
    "Si un giro Simple no cabe, prueba la U y después el lazo sobre la cabecera, con el menor recorte posible.":
        "Se uma manobra Simples não couber, tenta o U e depois o laço sobre a cabeceira, com o menor recuo possível.",
    "Consulta los motivos en el registro de QGIS, pestaña QBotaHelp.":
        "Consulte os motivos no registro do QGIS, aba QBotaHelp.",
    "Giros con recorte largo: {count}. Consulta la capa Recortes largos.":
        "Manobras com recuo longo: {count}. Consulte a camada Recuos longos.",
    "Avanzado": "Avançado",
    "Avanzado (modificado)": "Avançado (modificado)",
    "Forma del giro, recorte y aberturas. Los valores se aplican aunque la sección esté cerrada.":
        "Forma da manobra, recuo e aberturas. Os valores são aplicados mesmo com a seção fechada.",
    "Forma del giro": "Forma da manobra",
    "Usa la U si cabe entre las pasadas. Si no cabe, usa el lazo. Sobre la cabecera, la U sigue su trazado.":
        "Usa o U se couber entre as passadas. Se não couber, usa o laço. Sobre a cabeceira, o U segue o traçado dela.",
    "Requiere una separación entre pasadas de al menos dos radios de giro.":
        "Exige uma distância entre passadas de pelo menos dois raios de giro.",
    "Recta antes y después (m)": "Reta antes e depois (m)",
    "Tramo recto para levantar la sembradora, alinearla y volver a bajarla.":
        "Trecho reto para levantar a semeadora, alinhá-la e baixá-la novamente.",
    "La U no cabe entre estas pasadas. Salta pasadas o usa Lazo-Lámpara":
        "O U não cabe entre estas passadas. Pule passadas ou use Laço-Lâmpada",
    "Elige la forma de giro Automática, U o Lazo-Lámpara.": "Escolha a forma Automática, U ou Laço-Lâmpada.",
    "La recta antes y después del giro debe ser positiva o cero.":
        "A reta antes e depois da manobra deve ser positiva ou zero.",
    "Lazo-Lámpara": "Laço-Lâmpada",
    "Empalmes con BOTAFILLET.": "Conexões com BOTAFILLET.",
    "BOTA · Buscar cobertura total": "BOTA · Buscar cobertura total",
    "Busca el 100 % de cobertura en la zona de cada giro. Prueba BOTAFILLET y recurre a BOTA3 si hace falta.":
        "Busca 100% de cobertura na área de cada manobra. Testa o BOTAFILLET e usa o BOTA3 quando necessário.",
    "Tipo de maniobra": "Tipo de manobra",
    "Final de las pasadas": "Extremidades das passadas",
    "Sobre la cabecera": "Sobre a cabeceira",
    "Aumenta el recorte si hace falta apoyar la cabeza del lazo en la cabecera.":
        "Aumenta o recuo, se necessário, para que a curva do laço toque a cabeceira.",
    "Ubicación del lazo": "Posição do laço",
    "Recorte A (m)": "Recuo A (m)",
    "Recorte mín. A (m)": "Recuo mín. A (m)",
    "Automática": "Automática",
    "Desde las pasadas": "A partir das passadas",
    "Desde el eje de salida": "A partir do eixo de saída",
    "Abertura": "Abertura",
    "Al entrar en la cabecera (m)": "Ao entrar na cabeceira (m)",
    "Al salir de la cabecera (m)": "Ao sair da cabeceira (m)",
    "Distancia extra por fuera de cada pasada.": "Distância extra para fora de cada passada.",
    "Ambas distancias se miden desde el eje de la pasada que llega a la cabecera.":
        "As duas distâncias são medidas a partir do eixo da passada que chega à cabeceira.",
    "Cabeceras y pasadas": "Cabeceiras e passadas",
    "Marcar cabeceras": "Selecionar cabeceiras",
    "Quitar última": "Remover última",
    "Marcar pasadas": "Selecionar passadas",
    "Haz clic en una pasada o arrastra el mouse cruzando varias.":
        "Clique em uma passada ou arraste o mouse sobre várias.",
    "Marcar inicio": "Marcar início",
    "Selección": "Seleção",
    "Cada N": "A cada N",
    "Orden de pasadas": "Ordem das passadas",
    "Orden de las pasadas": "Ordem das passadas",
    "Cada N pasadas": "A cada N passadas",
    "Subir": "Subir",
    "Bajar": "Descer",
    "Invertir": "Inverter",
    "Quitar": "Remover",
    "Ajustar empalmes": "Ajustar conexões",
    "Nueva selección": "Nova seleção",
    "Área de trabajo": "Área de trabalho",
    "CRS del proyecto": "SRC do projeto",
    "CRS de trabajo": "SRC de trabalho",
    "Elegir límite": "Selecionar limite",
    "Límite de circulación": "Limite de circulação",
    "Elegir polígono": "Selecionar polígono",
    "Recorte de cobertura": "Recorte da cobertura",
    "Generar recorrido": "Gerar percurso",
    "Cancelar": "Cancelar",
    "Marca las cabeceras y las pasadas en el mapa.": "Selecione as cabeceiras e as passadas no mapa.",
    "Perfil activo: {name}.": "{name} é o perfil ativo.",
    "Perfil guardado: {name}.": "Perfil {name} salvo.",
    "Marca primero la primera pasada.": "Selecione a primeira passada.",
    "Haz clic en las cabeceras. Otro clic sobre la misma cabecera la quita.":
        "Clique nas cabeceiras. Para remover uma cabeceira, clique nela de novo.",
    "Haz clic en una pasada o mantén el botón izquierdo y arrastra cruzando varias.":
        "Clique em uma passada ou mantenha o botão esquerdo pressionado e arraste sobre várias.",
    "Haz clic cerca del extremo inicial de la primera pasada.":
        "Clique perto da extremidade inicial da primeira passada.",
    "Haz clic en el polígono que limita la cobertura de los giros.":
        "Clique no polígono que delimita a cobertura das manobras.",
    "Haz clic en el polígono de circulación dentro del mapa.":
        "Clique no polígono de circulação no mapa.",
    "QBotaHelp manual. Haz clic en el tramo de cabecera que quieres conservar.":
        "Clique no trecho da cabeceira que você quer usar.",
    "Haz clic en el lado de la pasada que quieres conectar con la cabecera.":
        "Clique no lado da passada que você quer conectar à cabeceira.",
    "Clic derecho para terminar.": "Clique com o botão direito para sair da ferramenta.",
    "El arrastre no cruzó ninguna pasada.": "O traço do mouse não cruzou nenhuma passada.",
    "Extremo inicial actualizado.": "Ponto de início atualizado.",
    "No hay capas visibles del tipo solicitado.": "Nenhuma camada desse tipo está visível.",
    "No se encontró una geometría en ese punto.": "Nenhuma geometria foi encontrada nesse ponto.",
    "Polígono elegido": "Polígono selecionado",
    "Límite elegido": "Limite selecionado",
    "{headers} cabeceras · {passes} pasadas": "{headers} cabeceiras · {passes} passadas",
    "{count} cabeceras": "{count} cabeceiras",
    "Inicio": "Início",
    "Inicio propuesto": "Início sugerido",
    "QBotaHelp manual": "Conexão manual",
    "Cabecera → pasada": "Cabeceira → passada",
    "Pasada → cabecera": "Passada → cabeceira",
    "Sentido": "Sentido",
    "Empalme": "Conexão",
    "Generar empalme": "Gerar conexão",
    "Empalme añadido a {layer}.": "Conexão adicionada à camada {layer}.",
    "Cobertura pendiente: {area:.2f} m².": "Faltam cobrir {area:.2f} m².",
    "QBotaHelp manual cancelado.": "Conexão manual cancelada.",
    "Empalmes del salto {first} → {last}": "Conexões entre as passadas {first} e {last}",
    "Pasada {number} → cabecera": "Passada {number} → cabeceira",
    "Cabecera → pasada {number}": "Cabeceira → passada {number}",
    "Aplicar y recalcular": "Aplicar e recalcular",
    "Automático": "Automático",
    "Tipo": "Tipo",
    "Radio de entrada en la cabecera (m)": "Raio de entrada na cabeceira (m)",
    "Radio de salida de la cabecera (m)": "Raio de saída da cabeceira (m)",
    "Radio de giro en el empalme (m)": "Raio de giro na conexão (m)",
    "Giro simple": "Manobra simples",
    "Radio de concordancia de BOTA (m)": "Raio de concordância do BOTA (m)",
    "En Giro simple ajusta el empalme. En BOTA ajusta el arco principal.":
        "Na Manobra simples, ajusta o raio da conexão. No BOTA, ajusta o raio do arco principal.",
    "{error} Abre Configurar parámetros para ajustarlos.":
        "{error} Abra Configurar parâmetros para corrigir os valores.",
    "Calculando el recorrido…": "Calculando o percurso…",
    "Cancelando el cálculo…": "Cancelando o cálculo…",
    "El giro recortaría menos que el recorte mínimo A":
        "A manobra teria um recuo menor que o recuo mínimo A",
    "Error interno ({name}). Consulta el registro de QGIS, pestaña QBotaHelp.":
        "Erro interno ({name}). Consulte o registro do QGIS, aba QBotaHelp.",
    "{context} · Salto {first} → {last}: la recta antes o después del giro sigue una curva de la pasada.":
        "{context} · Transição {first} → {last}: a reta antes ou depois da manobra segue uma curva da passada.",
    "Rectas sobre un tramo curvo de la pasada: {count}. Consulta el registro de QGIS.":
        "Retas sobre um trecho curvo da passada: {count}. Consulte o registro do QGIS.",
    "Aviso: hay arcos con una distancia máxima menor que la mínima entre vértices. En ellos se aplica la máxima.":
        "Aviso: há arcos com distância máxima menor que a mínima entre vértices. Neles vale a máxima.",
    "Cálculo cancelado.": "Cálculo cancelado.",
    "pasada": "passada",
    "pasadas": "passadas",
    "maniobra": "manobra",
    "maniobras": "manobras",
    "salto pendiente": "transição pendente",
    "saltos pendientes": "transições pendentes",
    "Cobertura de las pasadas en los giros {percent} · {area} m² pendientes.":
        "Cobertura nas manobras {percent} · {area} m² sem cobertura.",
    "Cobertura completa en los giros evaluados.": "Cobertura completa nas manobras avaliadas.",
    "Sin región de giro para evaluar.": "Nenhuma área de manobra para avaliar.",
    "Abertura distinta de la pedida en {count} de los giros. Consulta Maniobras.":
        "Em {count} manobra(s), a abertura ficou diferente da solicitada. Consulte a camada Manobras.",

    # Preferences
    "Indicar": "Informar",
    "QBotaHelp — Configurar parámetros": "Configurar parâmetros do QBotaHelp",
    "Perfil de máquina": "Perfil da máquina",
    "Nuevo perfil": "Novo perfil",
    "Renombrar": "Renomear",
    "Eliminar": "Excluir",
    "La eliminación se aplica al guardar los cambios.": "O perfil é excluído quando você salva.",
    "Compartidos": "Parâmetros gerais",
    "Radio mínimo de la máquina (m)": "Raio mínimo de giro da máquina (m)",
    "Ancho de trabajo (m)": "Largura de trabalho (m)",
    "Distancia máx. entre vértices (m)": "Distância máx. entre vértices (m)",
    "Tolerancia de conexión (m)": "Tolerância de conexão (m)",
    "Radio de giro de la máquina (m)": "Raio de giro da máquina (m)",
    "Concordancia mínima (m)": "Raio mínimo de concordância (m)",
    "Concordancia máxima (m)": "Raio máximo de concordância (m)",
    "Seguridad de la línea guía (m)": "Segurança da linha guia (m)",
    "Seguridad máxima de la línea guía (m)": "Segurança máxima da linha guia (m)",
    "Sin rango": "Sem faixa",
    "BOTA3 prueba márgenes mayores si queda un giro pendiente o un hueco de cobertura.":
        "O BOTA3 testa margens maiores se houver uma manobra pendente ou uma falha de cobertura.",
    "La seguridad máxima debe ser igual o mayor que la inicial, o cero para desactivar el rango.":
        "A segurança máxima deve ser igual ou maior que a inicial. Use zero para desativar a faixa.",
    "Seguridad de la línea guía aplicada: {margin:.3f} m.": "Segurança aplicada à linha guia: {margin:.3f} m.",
    "Distancia mín. entre vértices (m)": "Distância mín. entre vértices (m)",
    "Se usa en BOTA3 y al verificar toda la maniobra. Con cero, se aplica solo el máximo.":
        "Vale para o BOTA3 e para a verificação de toda a manobra. Com zero, aplica apenas o máximo.",
    "Guardar": "Salvar",
    "Nombre de la máquina": "Nome da máquina",
    "Indica un nombre para el perfil.": "Informe um nome para o perfil.",
    "Ya existe un perfil con ese nombre.": "Já existe um perfil com esse nome.",
    "Renombrar perfil": "Renomear perfil",
    "Desde (°)": "De (°)",
    "Hasta (°)": "Até (°)",
    "Radio (m)": "Raio (m)",
    "Añadir rango": "Adicionar faixa",
    "Quitar rango": "Remover faixa",
    "Restablecer valores de BotaHelp": "Restaurar valores do BotaHelp",
    "Cada rango incluye el ángulo inicial y excluye el final, salvo 180°. "
    "Fuera de los rangos, QBotaHelp usa el radio mínimo de la máquina.":
        "Cada faixa inclui o ângulo inicial. O ângulo final só é incluído em 180°. "
        "Fora das faixas, o QBotaHelp usa o raio mínimo de giro da máquina.",

    # Published results
    "QBotaHelp · Generar recorrido": "QBotaHelp · Gerar percurso",
    "Números de pasada": "Números das passadas",
    "Saltos pendientes": "Transições pendentes",
    "Recorrido": "Percurso",
    "Pasadas": "Passadas",
    "Huecos de cobertura": "Falhas de cobertura",
    "Trazado existente": "Traçado existente",
    "QBotaHelp · Empalmes manuales": "QBotaHelp · Conexões manuais",
    "Añadir empalme QBotaHelp": "Adicionar conexão do QBotaHelp",
    "Sin cabecera común": "Sem cabeceira em comum",
    "Conexión de cabecera ambigua": "Mais de uma conexão possível na cabeceira",
    "El giro no cabe con estos parámetros": "O giro não cabe com esses parâmetros",
    "El lazo no se puede apoyar en la cabecera con estos parámetros":
        "O laço não pode tocar a cabeceira com esses parâmetros",
    "El lazo no cabe junto a la cabecera con el radio de la máquina":
        "O laço não cabe junto à cabeceira com o raio de giro da máquina",
    "El recorte del lazo agota una de las pasadas": "O recuo do laço usa todo o comprimento de uma das passadas",
    "El redondeo de la cabecera no cabe con el radio mínimo y la tolerancia configurados":
        "A curva na cabeceira não cabe com o raio mínimo e a tolerância configurados",
    "El tipo o radio elegido para el empalme no cabe": "O tipo ou o raio escolhido para a conexão não cabe",
    "El giro sale del límite de circulación": "O giro sai do limite de circulação",
    "Los giros se superponen en la pasada": "Os giros se sobrepõem na passada",

    # Errors shown by the panel and the preferences dialog
    "Elige un CRS proyectado en metros.": "Escolha um SRC projetado em metros.",
    "Elige un CRS de trabajo proyectado en metros.": "Escolha um SRC de trabalho projetado em metros.",
    "La cabecera está cerrada. Usa una línea abierta.": "A cabeceira está fechada. Use uma linha aberta.",
    "Elige una pasada diferente de la cabecera.": "Escolha uma linha de passada diferente da cabeceira.",
    "Marca al menos una pasada.": "Selecione pelo menos uma passada.",
    "Marca el extremo inicial de la primera pasada.": "Marque a extremidade inicial da primeira passada.",
    "La línea contiene una coordenada inválida.": "A linha contém uma coordenada inválida.",
    "La línea debe tener al menos dos vértices distintos.": "A linha precisa ter pelo menos dois vértices distintos.",
    "Cada N requiere un entero positivo.": "Informe um número inteiro positivo para A cada N.",
    "Cada rango debe tener ángulos entre 0° y 180°, un inicio menor que el fin y un radio positivo.":
        "Cada faixa precisa ter ângulos entre 0° e 180°, com início menor que o fim, e raio positivo.",
    "Los rangos de ángulo no pueden superponerse.": "As faixas de ângulo não podem se sobrepor.",
    "Indica un radio mínimo positivo y una tolerancia válida.": "Informe um raio mínimo positivo e uma tolerância válida.",
    "Elige el modo Simple, BOTA o Lazo-Lámpara.": "Escolha o modo Simples, BOTA ou Laço-Lâmpada.",
    "La distancia máxima entre vértices debe ser positiva.": "A distância máxima entre vértices deve ser positiva.",
    "La distancia mínima entre vértices debe estar entre cero y la máxima.":
        "A distância mínima entre vértices deve estar entre zero e a máxima.",
    "La seguridad de la línea guía debe ser mayor o igual a cero.":
        "A margem de segurança da linha guia deve ser maior ou igual a zero.",
    "El recorte A debe ser positivo o cero.": "O recuo A deve ser positivo ou zero.",
    "Las aberturas deben ser mayores o iguales a cero.": "As aberturas devem ser maiores ou iguais a zero.",
    "BOTA requiere un ancho positivo y radios válidos, iguales o mayores al mínimo.":
        "O modo BOTA exige largura positiva e raios iguais ou maiores que o mínimo.",
    "El máximo de concordancia debe ser igual o mayor al mínimo.":
        "O raio máximo de concordância deve ser igual ou maior que o mínimo.",
    "Tipo de empalme inválido.": "Tipo de conexão inválido.",
    "Los radios de cada empalme deben respetar el mínimo de la máquina.":
        "Os raios de cada conexão devem respeitar o mínimo de giro da máquina.",
    "No se pudo calcular el cruce de la cabecera con la pasada.":
        "Não foi possível calcular a interseção entre a cabeceira e a passada.",
    "La cabecera y la pasada se superponen. Elige dos tramos con un cruce definido.":
        "A cabeceira e a passada se sobrepõem. Escolha dois trechos que se cruzem em um ponto.",
    "La pasada debe tocar la cabecera dentro de la tolerancia configurada.":
        "A passada deve chegar à cabeceira dentro da tolerância configurada.",
    "El empalme no cabe en los tramos elegidos con los parámetros de la máquina.":
        "A conexão não cabe nos trechos selecionados com os parâmetros da máquina.",
    "Los ajustes por empalme se aplican en Simple y BOTA.": "Os ajustes de conexão se aplicam aos modos Simples e BOTA.",
    "Selecciona al menos una pasada.": "Selecione pelo menos uma passada.",
    "El salto ajustado ya no pertenece al recorrido.": "A transição ajustada já não faz parte do percurso.",
    "El polígono seleccionado tiene una geometría inválida.": "O polígono selecionado tem uma geometria inválida.",
    "La capa de {label} ya no está en el proyecto.": "A camada de {label} já não está no projeto.",
    "La geometría de {label} ya no está disponible.": "A geometria de {label} já não está disponível.",
    "El tramo de {label} ya no existe.": "O trecho de {label} já não existe.",
    "El tramo de {label} cambió. Vuelve a seleccionarlo.": "O trecho de {label} mudou. Selecione-o novamente.",
    "No se pudo reproyectar {label}.": "Não foi possível reprojetar {label}.",
    "el arrastre": "o traço do mouse",
    "No se pudo seleccionar sobre {layer}.": "Não foi possível selecionar linhas na camada {layer}.",
    "No se pudo localizar el contacto con las cabeceras seleccionadas.":
        "Não foi possível localizar o contato com as cabeceiras selecionadas.",
    "No se pudo delimitar la pasada en la cabecera.": "Não foi possível delimitar a passada na cabeceira.",
    "No se pudo leer el polígono seleccionado.": "Não foi possível ler o polígono selecionado.",
    "No se pudo crear la capa {name}.": "Não foi possível criar a camada {name}.",
    "No se pudieron crear los campos de {name}.": "Não foi possível criar os campos de {name}.",
    "No se pudieron escribir los resultados de {name}.": "Não foi possível gravar os resultados de {name}.",
    "No se pudo agregar el empalme a la capa manual.": "Não foi possível adicionar a conexão à camada manual.",
    "tramo {number}": "trecho {number}",
    "Verificar y ajustar vértices": "Verificar e ajustar vértices",
    "Revisa la distancia entre vértices de cada maniobra generada.":
        "Verifica a distância entre os vértices de cada manobra gerada.",
    "Dist. máx. entre vértices del arco de giro (m)": "Dist. máx. entre vértices do arco de giro (m)",
    "Dist. máx. entre vértices de la concordancia (m)": "Dist. máx. entre vértices da concordância (m)",
    "Usar máximo compartido": "Usar máximo compartilhado",
    "Las distancias máximas de los arcos deben ser positivas o usar el máximo compartido.":
        "As distâncias máximas dos arcos devem ser positivas ou usar o máximo compartilhado.",
    "La distancia máxima por rango debe ser positiva o usar el máximo compartido.":
        "A distância máxima por faixa deve ser positiva ou usar o máximo compartilhado.",
    "Separación menor que la mínima": "Espaçamento abaixo do mínimo",
    "Separación mayor que la máxima": "Espaçamento acima do máximo",
    "El ajuste sale del límite de circulación": "O ajuste ultrapassa o limite de circulação",
    "El ajuste introduce un cruce en la maniobra": "O ajuste cria um cruzamento na manobra",
    "El ajuste pierde el apoyo en la cabecera": "O ajuste perde o apoio na cabeceira",
    "El ajuste supera la tolerancia de la cabecera": "O ajuste ultrapassa a tolerância da cabeceira",
    "El ajuste aumenta el hueco de cobertura": "O ajuste aumenta a falha de cobertura",
    "Maniobras con excepciones de vértices ({count}). Consulta la capa Maniobras.":
        "Manobras com exceções de vértices ({count}). Consulte a camada Manobras.",
}

FIELD_ALIASES = {
    "vertices_fuera_rango": "Espaçamentos fora da faixa",
    "motivo_vertices": "Observações sobre os vértices",
    "recorte_salida_m": "Recuo da saída (m)",
    "detalle": "Detalhe",
    "ajuste_cabecera_m": "Ajuste na cabeceira (m)",
    "angulo": "Ângulo (°)",
    "angulo_entrada": "Ângulo de entrada (°)",
    "angulo_salida": "Ângulo de saída (°)",
    "area_m2": "Área (m²)",
    "cabeceras": "Cabeceiras",
    "cobertura_pct": "Cobertura (%)",
    "concord_entrada_m": "Raio de concordância na entrada (m)",
    "concord_salida_m": "Raio de concordância na saída (m)",
    "concordancia_m": "Raio de concordância (m)",
    "der_lograda_m": "Abertura direita obtida (m)",
    "der_pedida_m": "Abertura direita solicitada (m)",
    "desde": "Da passada",
    "entrada_lograda_m": "Abertura obtida na entrada da cabeceira (m)",
    "entrada_pedida_m": "Abertura solicitada na entrada da cabeceira (m)",
    "hasta": "Até a passada",
    "hueco_m2": "Área sem cobertura (m²)",
    "invertida": "Invertida",
    "izq_lograda_m": "Abertura esquerda obtida (m)",
    "izq_pedida_m": "Abertura esquerda solicitada (m)",
    "longitud_m": "Comprimento (m)",
    "maquina": "Máquina",
    "motivo": "Motivo",
    "numero": "Número",
    "orden": "Ordem",
    "origen": "Origem",
    "pasada": "Passada",
    "radio_bota_m": "Raio do BOTA3 (m)",
    "radio_central_m": "Raio central (m)",
    "radio_concord_m": "Raio de concordância (m)",
    "radio_fijo": "Raio BOTA3 na entrada da cabeceira (m)",
    "radio_variable": "Raio BOTA3 na saída da cabeceira (m)",
    "recorte_a_m": "Recuo A (m)",
    "recorte_entrada_m": "Recuo da entrada (m)",
    "recta_entrada_m": "Reta da entrada (m)",
    "recta_salida_m": "Reta da saída (m)",
    "seguridad_salida_m": "Segurança da guia na saída (m)",
    "seguridad_entrada_m": "Segurança da guia na entrada (m)",
    "referencia_abertura": "Referência da abertura",
    "salida_lograda_m": "Abertura obtida na saída da cabeceira (m)",
    "salida_pedida_m": "Abertura solicitada na saída da cabeceira (m)",
    "sentido": "Sentido",
    "tipo": "Tipo",
    "tipo_entrada": "Tipo de entrada",
    "tipo_salida": "Tipo de saída",
    "ubicacion_lazo": "Posição do laço",
}
