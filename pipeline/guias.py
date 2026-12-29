"""Contenido editorial original de Menor Precio: guías para el consumidor y textos por rubro."""
from __future__ import annotations

GUIAS: list[dict] = [
    {
        "slug": "como-calcular-promociones-supermercado",
        "etiqueta": "Promociones",
        "lectura": "6 min de lectura",
        "titulo": "Cómo calcular si conviene un 2do al 50%, 3×2 o descuento directo en el súper",
        "descripcion": (
            "Tabla práctica para convertir cualquier promoción de supermercado a su descuento real por unidad, "
            "detectar precios de lista inflados y aprovechar topes bancarios sin gastar de más."
        ),
        "seo_titulo": "50% de descuento en la segunda unidad y 3×2",
        "seo_descripcion": (
            "¿Cuánto ahorrás con 50% de descuento en la segunda unidad? Equivale al 25% real. "
            "Tabla con 2×1, 3×2, 70% en la 2da y trucos para no pagar de más."
        ),
        "resumen": (
            "No todas las promos que parecen enormes te hacen ahorrar lo mismo. Aprendé a pasar 2do al 50%, "
            "3×2, 4×3 y topes bancarios a porcentaje real por unidad antes de llenar el changuito."
        ),
        "cta_texto": "Ver las mejores ofertas detectadas hoy",
        "cta_url": "/ofertas/",
        "contenido_html": """
<p>
  Un <strong>50% de descuento en la segunda unidad equivale a un 25% de rebaja real sobre el total</strong> (pagás el 75% de
  dos productos al precio de lista). En los supermercados argentinos la cartelería promocional suele llamar mucho más la atención
  que el precio unitario: <em>«2da unidad al 70%»</em>, <em>«3×2»</em>, <em>«Llevando 4 pagás 3»</em> o <em>«30% con billetera digital»</em>.
  El problema es que casi ninguna etiqueta muestra en grande cuánto termina saliendo efectivamente cada unidad ni si ese
  precio promocional es realmente más bajo que el precio de lista regular de otra cadena.
</p>

<h2>Tabla de conversión: cuál es el descuento real de cada promoción</h2>
<p>
  Para comparar manzanas con manzanas, siempre conviene traducir la promoción a <strong>descuento efectivo por unidad</strong>.
  La fórmula es sencilla: dividís el total que pagás por la cantidad total que te llevás, y lo comparás contra el precio regular
  de una sola unidad.
</p>

<div class="tabla-scroll">
  <table class="tabla tabla-compacta">
    <thead>
      <tr>
        <th>Promoción en góndola</th>
        <th class="num">Unidades mínimas</th>
        <th class="num">Descuento real por unidad</th>
        <th>Cuándo conviene</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>2×1</strong></td>
        <td class="num">2</td>
        <td class="num"><strong>50,0%</strong></td>
        <td>Casi siempre, salvo que el precio de lista esté inflado frente a otras cadenas.</td>
      </tr>
      <tr>
        <td><strong>2da unidad al 80%</strong></td>
        <td class="num">2</td>
        <td class="num"><strong>40,0%</strong></td>
        <td>Excelente en productos no perecederos (aceite, fideos, limpieza, café).</td>
      </tr>
      <tr>
        <td><strong>2da unidad al 70%</strong></td>
        <td class="num">2</td>
        <td class="num"><strong>35,0%</strong></td>
        <td>Muy buena si el precio base coincide con la mediana del mercado.</td>
      </tr>
      <tr>
        <td><strong>3×2</strong></td>
        <td class="num">3</td>
        <td class="num"><strong>33,3%</strong></td>
        <td>Conviene en consumos habituales; cuidado con lácteos o frescos de vencimiento corto.</td>
      </tr>
      <tr>
        <td><strong>2da unidad al 50%</strong></td>
        <td class="num">2</td>
        <td class="num"><strong>25,0%</strong></td>
        <td>Es la más habitual, pero muchas veces un competidor vende 1 unidad a ese mismo precio sin obligarte a llevar dos.</td>
      </tr>
      <tr>
        <td><strong>4×3</strong></td>
        <td class="num">4</td>
        <td class="num"><strong>25,0%</strong></td>
        <td>Exige desembolsar el triple que una unidad para lograr el mismo 25% que un 2do al 50%.</td>
      </tr>
      <tr>
        <td><strong>6×5</strong></td>
        <td class="num">6</td>
        <td class="num"><strong>16,7%</strong></td>
        <td>Solo útil en bebidas o latas de mucho consumo; exige inmovilizar bastante dinero.</td>
      </tr>
    </tbody>
  </table>
</div>

<h2>La trampa del «precio de lista inflado»</h2>
<p>
  Supongamos que un paquete de yerba mate de 1 kg tiene una mediana de mercado de <strong>$4.200</strong> entre cadenas.
  Si el supermercado A lo publica a <strong>$5.400</strong> con un cartel de <em>«2da unidad al 50%»</em>, el precio efectivo
  por paquete te queda en <strong>$4.050</strong> (pagás $8.100 por los dos). Si el supermercado B lo tiene a <strong>$3.950</strong>
  sin ninguna promo, comprar una sola unidad en B es más barato y no te obliga a inmovilizar el doble de plata.
</p>

<div class="guia-callout">
  <strong>Regla rápida antes de agarrar una promo por volumen:</strong> buscá el producto en
  <a href="/">Menor Precio</a> o en la sección de <a href="/ofertas/">Ofertas y folletos</a> y mirá la
  <strong>mediana del mercado</strong>. Si el precio efectivo con promo no baja al menos un 10% respecto de la mediana,
  no es una oportunidad real.
</div>

<h2>Cómo calcular el tope de reintegro de bancos y billeteras</h2>
<p>
  Otro error frecuente ocurre con los descuentos bancarios o de billeteras virtuales (por ejemplo, <em>«25% de reintegro
  con tope de $10.000 por semana»</em>). El <strong>gasto óptimo</strong> donde aprovechás exactamente el 100% del beneficio
  se calcula dividiendo el tope por el porcentaje expresado en decimal:
</p>
<ul class="lista-util">
  <li><strong>25% con tope $10.000:</strong> $10.000 ÷ 0,25 = <strong>$40.000</strong> de compra máxima óptima. Si gastás $80.000, el descuento real cae a la mitad (12,5%).</li>
  <li><strong>30% con tope $12.000:</strong> $12.000 ÷ 0,30 = <strong>$40.000</strong>.</li>
  <li><strong>20% con tope $8.000:</strong> $8.000 ÷ 0,20 = <strong>$40.000</strong>.</li>
</ul>
<p>
  Si necesitás hacer una compra grande, dividirla entre distintos días de promoción o entre los medios de pago del grupo familiar
  suele rendir mucho más que concentrar todo en un solo ticket por encima del tope.
</p>

<h2>Cuatro preguntas antes de sumar una oferta al changuito</h2>
<ol class="lista-util">
  <li><strong>¿Lo iba a comprar igual?</strong> Comprar algo innecesario con 35% de descuento sigue siendo gastar un 65% de más.</li>
  <li><strong>¿Llego a consumirlo antes del vencimiento?</strong> En yogures, quesos, fiambres y panificados, tirar una unidad borra de golpe cualquier 3×2.</li>
  <li><strong>¿Es acumulable con el descuento de mi banco?</strong> Muchas cadenas excluyen productos con promo de góndola de los reintegros bancarios: revisá la letra chica en caja o en el folleto.</li>
  <li><strong>¿Incluye el descuento en todos los locales?</strong> Algunas promociones rigen solo para compra online o para formatos hipermercado, no para locales de cercanía.</li>
</ol>
""",
    },
    {
        "slug": "guia-cortes-de-carne-ahorrar-por-kilo",
        "etiqueta": "Carnicería",
        "lectura": "7 min de lectura",
        "titulo": "Guía de cortes de carne en Argentina: equivalencias, rendimientos y cómo ahorrar por kilo",
        "descripcion": (
            "Cómo comparar precios de carne vacuna, cerdo y pollo por kilo real comestible, qué cortes reemplazan "
            "a los más caros en milanesas, guisos y parrilla, y dónde ver el precio actualizado de 53 cortes."
        ),
        "resumen": (
            "El precio del cartel no cuenta toda la historia: hueso, grasa y rendimiento cambian el costo real del plato. "
            "Equivalencias concretas para ahorrar sin resignar calidad en vacuno, cerdo y pollo."
        ),
        "cta_texto": "Comparar precios de carne fresca por kg",
        "cta_url": "/precios/carne_fresca/",
        "contenido_html": """
<p>
  La carne es uno de los rubros que más pesa en el presupuesto mensual de los hogares argentinos y, al mismo tiempo,
  uno de los que presenta mayores diferencias de precio entre supermercados, barrios y tipos de corte. En nuestro
  relevamiento diario de <a href="/precios/carne_fresca/">Carne fresca (cortes)</a> seguimos más de 50 cortes por kilogramo
  de vacuno, cerdo, pollo y cordero, donde no es raro encontrar brechas del <strong>30% al 60%</strong> para el mismo corte
  en una misma semana.
</p>

<h2>Precio por kilo en bandeja vs. precio por kilo comestible</h2>
<p>
  Al elegir un corte conviene distinguir el <strong>peso bruto</strong> (lo que pagás en balanza) del <strong>rendimiento
  comestible</strong> después de limpiar grasa gruesa, hueso y merma de cocción:
</p>
<ul class="lista-util">
  <li><strong>Cortes magros sin hueso</strong> (nalga, bola de lomo, cuadrada, peceto, paleta, pechuga sin piel, carré sin hueso): rinden entre <strong>85% y 95%</strong>. Casi todo lo que pagás va al plato.</li>
  <li><strong>Cortes con hueso o mayor cobertura grasa</strong> (asado de tira, falda, osobuco, pechito de cerdo, pata y muslo): rinden entre <strong>55% y 75%</strong> según el recorte del carnicero.</li>
  <li><strong>Pollo entero fresco:</strong> suele tener el precio por kilo más bajo de toda la carnicería, pero entre carcasa, piel y menudos rinde cerca del <strong>65% al 70%</strong> de carne útil. Aun así, trozado en casa suele salir sensiblemente más barato que comprar suprema sola.</li>
</ul>

<h2>Reemplazos inteligentes según la comida que vas a preparar</h2>
<p>
  Muchas veces pagamos de más por costumbre, eligiendo el corte «clásico» de cada receta cuando existen alternativas
  equivalentes con precios mucho más bajos en la misma góndola:
</p>

<div class="tabla-scroll">
  <table class="tabla tabla-compacta">
    <thead>
      <tr>
        <th>Preparación</th>
        <th>Corte tradicional (más caro)</th>
        <th>Alternativas más económicas</th>
        <th>Clave de cocción</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Milanesas</strong></td>
        <td>Nalga o peceto</td>
        <td>Cuadrada, bola de lomo, paleta limpia o carré de cerdo</td>
        <td>Pedir corte fino y tiernizar suavemente antes de empanar.</td>
      </tr>
      <tr>
        <td><strong>Horno / braseado</strong></td>
        <td>Colita de cuadril o vacío</td>
        <td>Paleta, roast beef, tapa de nalga o bondiola de cerdo</td>
        <td>Cocción lenta (160 °C tapado con líquido) para máxima terneza.</td>
      </tr>
      <tr>
        <td><strong>Guisos y estofados</strong></td>
        <td>Cuadril o nalga en cubos</td>
        <td>Roast beef, tortuguita, carnaza común u osobuco</td>
        <td>El colágeno de estos cortes se funde en cocciones largas y da más sabor.</td>
      </tr>
      <tr>
        <td><strong>Plancha / bifes</strong></td>
        <td>Bife de chorizo o lomo</td>
        <td>Bife ancho, bife de paleta, cuadril o churrasco de cerdo</td>
        <td>Sartén o plancha bien caliente y sellado rápido sin secar el centro.</td>
      </tr>
      <tr>
        <td><strong>Parrilla</strong></td>
        <td>Asado centro, entraña o matambre</td>
        <td>Tapa de asado, vacío fino, pechito de cerdo o pata y muslo deshuesada</td>
        <td>Fuego moderado y más tiempo de brasa en cortes con tejido conectivo.</td>
      </tr>
    </tbody>
  </table>
</div>

<h2>El efecto del cerdo y el pollo en el presupuesto mensual</h2>
<p>
  En los últimos años el <strong>cerdo fresco</strong> (paleta, carré, pechito, bondiola, bola de lomo de cerdo) se consolidó
  en Argentina como el reemplazo directo más rendidor de la carne vacuna: ofrece aportes proteicos equivalentes y, según
  el día y la cadena, cuesta entre un <strong>25% y un 45% menos por kilo</strong> que su par vacuno.
</p>
<p>
  En pollo, comparar <strong>pata y muslo</strong> frente a <strong>pechuga/suprema</strong> también marca una diferencia
  notable: la pata y muslo suele costar menos de la mitad por kilo que la suprema, y deshuesada en casa sirve para salteados,
  milanesas, arrollados y parrilla.
</p>

<div class="guia-callout">
  <strong>Consejo práctico:</strong> revisá primero los cortes en oferta dentro de
  <a href="/ofertas/">Ofertas y folletos</a> (tocando el filtro <strong>Carne fresca (cortes)</strong>) y comparalos con
  la mediana nacional en <a href="/precios/carne_fresca/">Precios de carne fresca</a>. Si elegís tu localidad arriba,
  verás qué sucursal cercana tiene el mejor precio hoy.
</div>

<h2>Cómo conservar y fraccionar para aprovechar ofertas</h2>
<p>
  Cuando encontrás un corte de buena calidad con 20% o 30% de descuento real, comprar cantidad extra solo te hace ahorrar
  si la fraccionás correctamente al llegar a casa: separá en porciones de una comida usando separadores o bolsas herméticas,
  sacá la mayor cantidad de aire posible y rotulá fecha y corte antes de llevar al freezer. La carne vacuna en trozos se
  conserva bien hasta 6 meses a −18 °C; la picada conviene consumirla dentro de los 2 a 3 meses.
</p>
""",
    },
    {
        "slug": "reclamo-diferencia-precio-gondola-caja",
        "etiqueta": "Derechos",
        "lectura": "5 min de lectura",
        "titulo": "Qué hacer si en caja te cobran más que en la góndola: tus derechos paso a paso",
        "descripcion": (
            "Marco legal en Argentina (Ley 24.240, Resolución 7/2002 y SEPA), cómo documentar la diferencia en el local, "
            "qué exigir en el momento y dónde hacer el reclamo formal gratis."
        ),
        "resumen": (
            "Si el precio exhibido en góndola es menor al que marca el escáner en caja, la ley te respalda. "
            "Paso a paso para resolverlo en el momento y cómo denunciar si el comercio no cumple."
        ),
        "cta_texto": "Ver cómo funciona el relevamiento SEPA",
        "cta_url": "/precios/como-funciona/",
        "contenido_html": """
<p>
  Es una situación que le pasó a casi cualquier persona que hace las compras: ves un producto en oferta o a determinado valor
  en el cartel de la góndola, pero cuando llegás a la línea de cajas el lector de código de barras marca un precio más alto.
  En Argentina este supuesto está contemplado de manera clara por la normativa de protección al consumidor.
</p>

<h2>Qué dice la ley argentina</h2>
<ul class="lista-util">
  <li><strong>Ley 24.240 de Defensa del Consumidor (artículos 4 y 7):</strong> la información sobre precios debe ser cierta, clara y detallada, y la oferta dirigida a consumidores potenciales indeterminados <strong>obliga a quien la emite</strong> durante todo el tiempo en que se realice.</li>
  <li><strong>Resolución 7/2002 (Exhibición de Precios) y Decreto 274/2019 (Lealtad Comercial):</strong> el precio exhibido en góndola, vidriera o folleto vigente debe coincidir exactamente con el cobrado en caja. Ante una discrepancia entre el precio exhibido y el registrado en el sistema, <strong>prevalece el menor precio exhibido</strong> para ese mismo producto (mismo código EAN, marca y presentación).</li>
  <li><strong>SEPA (Sistema Electrónico de Publicidad de Precios Argentinos):</strong> los comercios alcanzados están obligados a informar diariamente sus precios vigentes por sucursal a la Secretaría de Comercio de la Nación.</li>
</ul>

<h2>Paso a paso en el supermercado</h2>
<ol class="lista-util">
  <li><strong>Verificá el código y la presentación en el cartel:</strong> antes de reclamar, chequeá que el cartel corresponda exactamente al producto que agarraste (mismo sabor, peso y variedad; muchas veces los repositores apoyan un producto distinto encima de otro cartel).</li>
  <li><strong>Sacá una foto clara del cartel y del producto:</strong> si notás una oferta llamativa o sospechás que el sistema puede no estar actualizado, una foto con el celular donde se vea el precio, la vigencia y el producto ahorra discusiones en caja.</li>
  <li><strong>Pedí la verificación en caja o en Atención al Cliente:</strong> el cajero o supervisor suele enviar a alguien a verificar el cartel. Una vez constatado que el precio exhibido corresponde al producto y es menor, <strong>tienen que cobrarte el precio de góndola</strong> (o devolverte la diferencia si ya pagaste).</li>
  <li><strong>Si ya pagaste, revisá el ticket antes de salir:</strong> es mucho más rápido pedir el reintegro en el mostrador de Atención al Cliente en el momento, con el ticket y la foto del cartel en mano.</li>
  <li><strong>Pedí el Libro de Quejas si se niegan:</strong> todos los supermercados deben tenerlo a disposición. Dejá constancia con fecha, hora, producto, código EAN, precio exhibido y precio cobrado, y sacale foto a tu reclamo firmado.</li>
</ol>

<div class="guia-callout">
  <strong>Importante sobre precios en Menor Precio:</strong> los valores publicados en nuestro sitio provienen del
  volcado oficial del <strong>SEPA</strong> informado por cada comercio ese día. Si encontrás una diferencia entre el
  precio informado al SEPA y el precio real en góndola, podés reportarlo gratuitamente al teléfono del SEPA
  <strong>0800-666-1518</strong> (lunes a viernes de 9 a 18).
</div>

<h2>Dónde hacer un reclamo formal gratuito si el comercio no responde</h2>
<ul class="lista-util">
  <li><strong>Ventanilla Única Federal de Defensa del Consumidor:</strong> trámite 100% online desde <em>argentina.gob.ar/produccion/defensadelconsumidor</em>, adjuntando foto del ticket y del cartel de góndola.</li>
  <li><strong>Defensa del Consumidor provincial o municipal (OMIC):</strong> cada provincia y muchos municipios cuentan con oficinas locales gratuitas que citan a audiencia de conciliación.</li>
  <li><strong>COPREC / Mi Reclamo (CABA y jurisdicciones adheridas):</strong> instancias rápidas de mediación para controversias de consumo sin necesidad de abogado.</li>
</ul>

<p>
  Revisar el ticket dos minutos antes de salir del local es uno de los hábitos más efectivos para cuidar el bolsillo:
  detectar un solo error de cobro en una compra grande suele equivaler a varios puntos porcentuales de ahorro inmediato.
</p>
""",
    },
    {
        "slug": "precio-por-kilo-litro-y-reduflacion",
        "etiqueta": "Consumo inteligente",
        "lectura": "5 min de lectura",
        "titulo": "Precio por kilo o litro y «reduflación»: cómo detectar envases que achican contenido",
        "descripcion": (
            "Cómo usar el precio por unidad de medida en la góndola para comparar formatos distintos, detectar envases "
            "reducidos y comprobar cuándo el paquete «familiar» realmente conviene."
        ),
        "resumen": (
            "Dos paquetes parecen iguales pero uno trae 400 g y el otro 500 g. Cómo leer el precio por kilo o litro "
            "y evitar pagar más por menos producto."
        ),
        "cta_texto": "Explorar precios por categoría",
        "cta_url": "/precios/",
        "contenido_html": """
<p>
  ¿Alguna vez sentiste que un paquete de galletitas, un envase de queso crema o una botella de jabón líquido duran menos
  que antes aunque el paquete se vea casi idéntico? Ese fenómeno tiene nombre propio en economía del consumo:
  <strong>reduflación</strong> (<em>shrinkflation</em>), y consiste en reducir el peso o el volumen de un producto manteniendo
  el mismo precio o subiéndolo menos que la competencia para disimular el aumento.
</p>

<h2>Qué rubros sufren más cambios de gramaje</h2>
<p>
  En los supermercados argentinos los cambios de presentación son especialmente frecuentes en:
</p>
<ul class="lista-util">
  <li><strong>Galletitas y snacks:</strong> paquetes que pasaron de 150 g a 120 g o 108 g con envases de tamaño muy parecido.</li>
  <li><strong>Lácteos y quesos untables:</strong> potes que alternan entre 290 g, 300 g, 270 g y 190 g.</li>
  <li><strong>Limpieza y perfumería:</strong> botellas de detergente de 500 ml vs. 750 ml, jabón líquido de 800 ml vs. 900 ml o 3 L vs. 2,7 L, y rollos de papel higiénico con distinta cantidad de metros (30 m vs. 50 m vs. 80 m).</li>
  <li><strong>Almacén:</strong> latas de atún con distinto peso escurrido, paquetes de fideos de 400 g frente al clásico de 500 g, y yerba en bolsas de 500 g vs. 1 kg.</li>
</ul>

<h2>El truco definitivo: mirar siempre el precio por kilo, litro o metro</h2>
<p>
  En Argentina la normativa de exhibición exige que las etiquetas de góndola indiquen, además del precio de venta del envase,
  el <strong>precio por unidad de medida</strong> (por 1 kg, por 1 litro, por 100 g o por metro en el caso del papel).
  En nuestro buscador en vivo de <a href="/ofertas/">Ofertas y folletos</a> incluso podés ordenar directamente por
  <strong>«Menor precio por kg / L»</strong>.
</p>

<div class="tabla-scroll">
  <table class="tabla tabla-compacta">
    <thead>
      <tr>
        <th>Ejemplo comparativo</th>
        <th class="num">Contenido</th>
        <th class="num">Precio del envase</th>
        <th class="num">Precio real por kg / L</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Fideos Marca A</td>
        <td class="num">400 g</td>
        <td class="num">$1.280</td>
        <td class="num"><strong>$3.200 / kg</strong></td>
      </tr>
      <tr>
        <td>Fideos Marca B</td>
        <td class="num">500 g</td>
        <td class="num">$1.450</td>
        <td class="num"><strong>$2.900 / kg</strong> (más barato)</td>
      </tr>
      <tr>
        <td>Papel higiénico 4 rollos × 30 m</td>
        <td class="num">120 m</td>
        <td class="num">$2.640</td>
        <td class="num"><strong>$22,00 / metro</strong></td>
      </tr>
      <tr>
        <td>Papel higiénico 4 rollos × 50 m</td>
        <td class="num">200 m</td>
        <td class="num">$3.700</td>
        <td class="num"><strong>$18,50 / metro</strong> (más barato)</td>
      </tr>
    </tbody>
  </table>
</div>

<h2>Cuidado con el falso «formato ahorro»</h2>
<p>
  Aunque solemos asumir que el envase más grande siempre es más económico por kilo o litro, en la práctica ocurre lo contrario
  con bastante frecuencia: cuando un supermercado pone en promoción la presentación mediana (por ejemplo, aceite de 900 ml
  o yerba de 500 g) pero deja el envase grande a precio regular, <strong>dos envases chicos pueden salir más baratos que uno grande</strong>.
</p>

<div class="guia-callout">
  <strong>Chequeo de 5 segundos:</strong> en productos de limpieza concentrados (detergentes, jabón para la ropa),
  además del precio por litro fijate la cantidad de <strong>lavados o dosis</strong> que rinde el envase: un concentrado
  para diluir puede parecer más caro por litro pero costar la mitad por lavado.
</div>

<h2>Cómo usar Menor Precio para comparar presentaciones</h2>
<p>
  En la <a href="/">portada de Menor Precio</a> podés escribir el nombre genérico del producto (por ejemplo,
  <em>«aceite girasol»</em> o <em>«jabon liquido»</em>) y ver al instante la columna <strong>Presentación</strong> junto al
  precio más bajo de tu localidad. Y si estás parado frente a la góndola, el botón <strong>Escanear</strong> te permite leer
  el código de barras del envase con la cámara para saber en segundos si ese formato está caro o barato en tu zona.
</p>
""",
    },
    {
        "slug": "brechas-de-precios-entre-supermercados-y-provincias",
        "etiqueta": "Análisis de datos",
        "lectura": "6 min de lectura",
        "titulo": "Por qué un mismo producto puede costar el doble según el supermercado o la provincia",
        "descripcion": (
            "Análisis basado en los datos diarios del SEPA: qué explica la dispersión de precios entre formatos, "
            "cadenas y regiones de Argentina, y por qué la mediana es más confiable que el promedio."
        ),
        "resumen": (
            "Al comparar el mismo código de barras en más de 2.600 sucursales del país aparecen brechas enormes. "
            "Las 5 causas estructurales detrás de la dispersión y cómo leer nuestras estadísticas."
        ),
        "cta_texto": "Explorar las estadísticas abiertas de hoy",
        "cta_url": "/estadisticas/",
        "contenido_html": """
<p>
  Quien entra por primera vez a nuestra sección de <a href="/estadisticas/">Estadísticas y datos abiertos</a> suele sorprenderse
  por un dato concreto: un mismo producto idéntico —misma marca, mismo gramaje y exactamente el mismo código de barras EAN—
  puede mostrar diferencias de precio de entre <strong>35% y más de 100%</strong> el mismo día entre el supermercado más barato
  y el más caro del país.
</p>

<h2>Las 5 causas principales de la dispersión de precios</h2>
<ol class="lista-util">
  <li><strong>Formato del local:</strong> no tiene la misma estructura de costos un hipermercado o un mayorista de periferia que un local de proximidad en una esquina céntrica. Incluso dentro de una misma cadena, los precios de lista suelen ser más bajos en el formato hipermercado que en los locales chicos de barrio.</li>
  <li><strong>Estrategia de «productos gancho»:</strong> muchas cadenas bajan fuertemente el margen en 20 o 30 artículos visibles (leche, aceite, gaseosa líder, asado, papel higiénico) para atraer clientes, y compensan ese margen en categorías menos comparadas como perfumería, bazar o snacks.</li>
  <li><strong>Desfase de listas de precios:</strong> cuando un proveedor actualiza su lista, algunas cadenas trasladan el cambio el mismo lunes y otras recién a la semana siguiente o cuando renuevan stock. Durante esos días la brecha temporal se dispara.</li>
  <li><strong>Logística y flete regional:</strong> en provincias alejadas de los principales polos industriales y de distribución (especialmente Patagonia y sectores del NOA/NEA), el costo de transporte incide sobre todo en bebidas, lácteos refrigerados y productos pesados de almacén.</li>
  <li><strong>Promociones desacopladas del precio de lista:</strong> una cadena puede mantener un precio de lista alto pero operar casi toda la semana con descuentos del 25% al 35% para socios o medios de pago, mientras otra trabaja con «precios bajos todos los días» sin descuentos fuertes.</li>
</ol>

<h2>Por qué en Menor Precio usamos la mediana (y excluimos anomalías)</h2>
<p>
  En estadística de precios, el <strong>promedio aritmético</strong> es muy sensible a errores de carga: si un comercio carga por
  equivocación el precio de un bulto cerrado de 12 unidades como si fuera una unidad suelta, el promedio nacional se dispara y
  deja de representar lo que paga la gente.
</p>
<p>
  Por eso en Menor Precio aplicamos tres filtros transparentes cada día:
</p>
<ul class="lista-util">
  <li><strong>Usamos la mediana:</strong> el valor central cuando ordenás todas las sucursales de menor a mayor. No se distorsiona por extremos aislados.</li>
  <li><strong>Depuramos valores incongruentes:</strong> descartamos registros atípicos que quedan por debajo del 50% o por encima del 250% de la mediana entre cadenas cuando el producto está presente en al menos 3 cadenas.</li>
  <li><strong>Separamos estaciones de servicio de supermercados:</strong> las tiendas de conveniencia de ruta tienen otra estructura comercial y distorsionarían los rankings de supermercados.</li>
</ul>

<div class="guia-callout">
  <strong>Datos abiertos para periodistas, investigadores y consumidores:</strong> todos los indicadores de dispersión por
  producto, categoría, provincia y cadena se pueden consultar y descargar gratis en formato CSV, JSON y ZIP desde
  <a href="/estadisticas/">/estadisticas/</a> bajo licencia libre CC BY 4.0.
</div>

<h2>Cómo aprovechar estas brechas a tu favor</h2>
<p>
  La conclusión práctica no es recorrer cinco supermercados todos los días (el tiempo y el traslado también valen dinero), sino
  identificar qué cadenas de <a href="/precios/zona/">tu localidad</a> suelen ser más competitivas en cada rubro: por ejemplo,
  hacer la compra grande de almacén y limpieza en el hipermercado o mayorista más conveniente de tu zona, y resolver frescos o
  reposiciones puntuales mirando las ofertas vigentes del día.
</p>
""",
    },
    {
        "slug": "como-comparar-electrodomesticos-contado-cuotas",
        "etiqueta": "Electrodomésticos",
        "lectura": "6 min de lectura",
        "titulo": "Cómo comparar electrodomésticos en Argentina: contado, cuotas sin interés y tiendas especializadas",
        "descripcion": (
            "Cómo saber si las cuotas sin interés tienen costo oculto, cómo comparar supermercados contra Frávega, "
            "Naldo y Cetrogar, y qué revisar sobre garantía legal y consumo eléctrico antes de comprar."
        ),
        "resumen": (
            "Al comprar una heladera, lavarropas o Smart TV, la diferencia entre cadenas puede superar los $150.000. "
            "Guía práctica para comparar contado vs. cuotas y elegir con datos."
        ),
        "cta_texto": "Comparar precios de electrodomésticos",
        "cta_url": "/precios/electro/",
        "contenido_html": """
<p>
  A diferencia de una compra semanal de alimentos, equivocarse en la compra de un electrodoméstico —una heladera, un Smart TV,
  un lavarropas o un aire acondicionado— puede representar una diferencia de decenas o cientos de miles de pesos en una sola
  operación. Por eso en Menor Precio combinamos los precios de <a href="/precios/electro/">electrodomésticos relevados en supermercados (SEPA)</a>
  con accesos directos al mismo modelo en las principales tiendas especializadas del país (<strong>Frávega, Naldo y Cetrogar</strong>).
</p>

<h2>El paso más importante: comparar el mismo código de modelo</h2>
<p>
  Dos televisores de 50 pulgadas o dos heladeras de la misma marca pueden parecer iguales por fuera y tener precios muy distintos
  porque cambia la tecnología interna (por ejemplo, panel LED común vs. QLED, heladera cíclica vs. No Frost Inverter, lavarropas
  de 6 kg vs. 8 kg). Antes de decidir, verificá siempre el <strong>código de modelo exacto</strong> (por ejemplo,
  <code>UN50U8000F</code> o <code>HDR280F50B</code>).
</p>

<h2>Cómo detectar si las «cuotas sin interés» tienen interés oculto</h2>
<p>
  Es habitual ver un electrodoméstico publicado a <strong>$800.000 en 1 pago</strong> (o con 15% de descuento por transferencia)
  y a <strong>$960.000 en 6 cuotas «sin interés»</strong>. Aunque la cuota diga «sin interés», en realidad hay un recargo
  implícito del 20% respecto del valor contado.
</p>
<ul class="lista-util">
  <li><strong>Calculá la brecha contado vs. cuotas:</strong> dividí el precio total financiado por el precio contado. Si el recargo es bajo frente a la inflación esperada del plazo (por ejemplo, menos de 1,5% a 2% mensual), financiar puede convenirte.</li>
  <li><strong>Si el recargo es alto (20%–35% en 3 o 6 cuotas):</strong> solo conviene si no contás con liquidez; si tenés el efectivo disponible, el pago en 1 cuota con descuento real suele ser mucho mejor negocio.</li>
  <li><strong>Revisá siempre el CFT (Costo Financiero Total):</strong> cuando las cuotas tienen interés explícito, mirá el CFT efectivo anual y el monto exacto de cada cuota multiplicado por la cantidad de cuotas.</li>
</ul>

<h2>Supermercados vs. casas de electrodomésticos: cuándo gana cada uno</h2>
<p>
  No hay un ganador único. En los hipermercados (Carrefour, Coto, ChangoMâs, Jumbo) suelen aparecer liquidaciones agresivas en
  1 pago o descuentos bancarios muy fuertes en fechas puntuales, pero tienen menor surtido de modelos y menos opciones de envío
  programado. Las casas especializadas (Frávega, Naldo, Cetrogar) suelen ofrecer mayor variedad, retiro en sucursal en todo el
  país y planes en cuotas más largos.
</p>

<div class="guia-callout">
  <strong>Atajo útil:</strong> cuando abrís la ficha de cualquier televisor, heladera, lavarropas o microondas en
  <a href="/precios/electro/">Menor Precio Electrodomésticos</a>, vas a encontrar botones directos para buscar ese mismo
  modelo en Frávega, Naldo y Cetrogar y contrastar el precio de supermercado contra las tiendas especializadas en 10 segundos.
</div>

<h2>Dos detalles que ahorran plata después de la compra</h2>
<ul class="lista-util">
  <li><strong>Etiqueta de eficiencia energética:</strong> en heladeras y aires acondicionados (equipos que funcionan muchas horas al día), pasar de clase B a clase <strong>A o A++ Inverter</strong> reduce el consumo eléctrico mensual de forma sostenida durante 10 años.</li>
  <li><strong>Garantía legal mínima (Ley 24.240):</strong> todo producto nuevo tiene garantía legal obligatoria mínima de <strong>6 meses</strong> (la mayoría de las marcas grandes ofrece 12 meses). Guardá la factura digital y revisá que el equipo encienda y no tenga golpes dentro de las primeras 48 horas si fue envío a domicilio.</li>
</ul>
""",
    },
    {
        "slug": "como-armar-compra-inteligente-canasta-basica",
        "etiqueta": "Presupuesto familiar",
        "lectura": "5 min de lectura",
        "titulo": "Cómo organizar la compra mensual y semanal para gastar hasta 25% menos en la canasta básica",
        "descripcion": (
            "Método simple en 3 pasos para dividir tus compras entre secos, frescos y limpieza, combinar precios "
            "oficiales SEPA con folletos semanales y evitar gastos hormiga en el supermercado."
        ),
        "resumen": (
            "No hace falta recorrer cinco locales todos los días: con una rutina simple dividida en tres canastas "
            "y 10 minutos de comparación previa podés bajar sensiblemente el gasto mensual."
        ),
        "cta_texto": "Ver precios en tu localidad",
        "cta_url": "/precios/zona/",
        "contenido_html": """
<p>
  Ahorrar en el supermercado rara vez depende de encontrar una sola oferta milagrosa: la verdadera diferencia al final del mes
  sale de tener un <strong>método repetible</strong> que combine buena planificación, comparación rápida y control de compras
  impulsivas.
</p>

<h2>Paso 1: Dividí el gasto en tres canastas distintas</h2>
<p>
  Tratar todos los productos igual es lo que hace que termines pagando precios de cercanía en artículos donde podrías ahorrar
  un 30%. Conviene separar la compra del hogar en tres bloques:
</p>
<ol class="lista-util">
  <li><strong>Canasta de secos y limpieza (1 vez por mes o cada 15 días):</strong> aceite, arroz, fideos, yerba, azúcar, harina, café, conservas, jabón para la ropa, lavandina, papel higiénico y pañales. Son los rubros con mayor brecha entre locales chicos e hipermercados o mayoristas.</li>
  <li><strong>Canasta de frescos y carnicería (1 o 2 veces por semana):</strong> <a href="/precios/carne_fresca/">cortes de carne</a>, pollo, cerdo, lácteos, panificados y frutas/verduras. Acá mandan la frescura y las ofertas semanales puntuales.</li>
  <li><strong>Reposición de emergencia (tratar de reducirla al mínimo):</strong> las compras «de paso» al volver del trabajo sin lista suelen ser un 20% a 40% más caras y suman muchos productos no planeados.</li>
</ol>

<h2>Paso 2: Usá 10 minutos antes de salir con dos herramientas</h2>
<p>
  Antes de armar el changuito grande, una rutina de diez minutos desde el celular alcanza para planificar casi toda la compra:
</p>
<ul class="lista-util">
  <li><strong>Elegí tu localidad en Menor Precio:</strong> usando el buscador de localidad en la parte superior del sitio (o el botón de GPS), cada búsqueda te muestra precios y direcciones reales cerca tuyo.</li>
  <li><strong>Chequeá tus 8 o 10 productos más caros de la lista:</strong> no hace falta comparar los 50 ítems del changuito; con verificar los 10 que más pesan en plata (carne, aceite, café, yerba, queso, jabón líquido, pañales, bebidas) cubrís más del 65% del total del ticket.</li>
  <li><strong>Consultá <a href="/ofertas/">Ofertas y folletos</a>:</strong> combiná el buscador en vivo de 10 tiendas online con los folletos PDF vigentes para ver qué cadena concentró las mejores promos de la semana.</li>
</ul>

<h2>Paso 3: Evitá las cuatro fugas silenciosas del presupuesto</h2>
<ul class="lista-util">
  <li><strong>Ir a comprar con hambre o sin lista:</strong> está comprobado que eleva entre 15% y 25% la cantidad de productos impulsivos (snacks, bebidas, dulces) que terminan en el changuito.</li>
  <li><strong>Mirar solo la altura de los ojos en góndola:</strong> las marcas líderes pagan mejor ubicación a la altura visual; las segundas marcas o marcas propias de excelente relación precio-calidad suelen ubicarse en los estantes inferiores o superiores.</li>
  <li><strong>No comparar segundas marcas en básicos puros:</strong> en productos de un solo ingrediente (azúcar, sal, harina, arroz común, vinagre, lavandina, alcohol, arvejas en lata) la diferencia de calidad entre primera y segunda marca suele ser mínima frente a brechas de precio del 25% al 40%.</li>
  <li><strong>Desperdicio de alimentos:</strong> planificar 4 o 5 comidas base de la semana antes de comprar verduras y carnes evita tirar comida a la basura, que es el impuesto oculto más caro de cualquier hogar.</li>
</ul>

<div class="guia-callout">
  <strong>Consejo final:</strong> guardá los tickets de dos meses seguidos y sumá cuánto gastaste en cada rubro. Solo con ver
  en qué 3 categorías se va la mayor parte de tu presupuesto vas a saber exactamente dónde enfocar tus búsquedas en
  <a href="/">Menor Precio</a>.
</div>
""",
    },
    {
        "slug": "que-es-sepa-precios-claros-preguntas-frecuentes",
        "etiqueta": "Datos oficiales",
        "lectura": "5 min de lectura",
        "titulo": "Qué es SEPA (Precios Claros) y cómo verificar ofertas reales de supermercados",
        "descripcion": (
            "Respuestas claras a las dudas más frecuentes sobre el sistema oficial de precios diarios de Argentina, "
            "qué comercios informan, qué limitaciones tiene y cómo lo complementamos en Menor Precio."
        ),
        "resumen": (
            "Todo lo que necesitás saber sobre el dataset público SEPA — Precios Claros: cómo se actualiza cada día, "
            "por qué algunas cadenas difieren y cómo usar bien los datos oficiales."
        ),
        "cta_texto": "Leer metodología completa de Menor Precio",
        "cta_url": "/precios/como-funciona/",
        "contenido_html": """
<p>
  Gran parte de los precios históricos y por sucursal que ves en Menor Precio provienen del <strong>SEPA (Sistema Electrónico
  de Publicidad de Precios Argentinos)</strong>, conocido públicamente como <strong>Precios Claros</strong>, dependiente de la
  Secretaría de Comercio de la Nación. Acá respondemos las preguntas más frecuentes para que sepas exactamente qué significan
  los datos y cómo sacarles el mayor provecho.
</p>

<h2>¿Qué supermercados están obligados a informar al SEPA?</h2>
<p>
  Las cadenas de supermercados, hipermercados, autoservicios de gran escala y mayoristas que superan determinados umbrales
  de facturación deben enviar diariamente la lista de precios de venta al público de cada una de sus sucursales activas en todo
  el país. En nuestro relevamiento diario aparecen más de <strong>2.600 sucursales</strong> de cadenas nacionales y regionales
  como Carrefour, Coto, Día, Jumbo, Disco, Vea, ChangoMâs, Cooperativa Obrera, La Anónima y Toledo, entre otras.
</p>

<h2>¿Con qué frecuencia se actualizan los precios?</h2>
<p>
  Los comercios informan los archivos todos los días hábiles y fines de semana en el portal oficial de datos abiertos de la
  Nación. Menor Precio descarga el volcado más reciente, depura errores evidentes de carga, agrupa los cortes de carne fresca
  por kilo y regenera tanto el buscador como las <a href="/estadisticas/">estadísticas públicas</a>.
</p>

<h2>¿Por qué algunas promociones aparecen en la web del súper y no en SEPA?</h2>
<p>
  Cada cadena informa los campos de precio de lista y, de manera opcional o parcial, hasta dos leyendas promocionales.
  Algunas marcas (como Jumbo, Disco, Vea o ChangoMâs) suelen informar su precio de lista al SEPA pero publican sus descuentos
  de fin de semana, 2do al 50% o cupones exclusivamente en su tienda online o en su revista semanal.
</p>
<p>
  Por ese motivo creamos la sección <a href="/ofertas/">Ofertas y folletos</a>, que complementa al SEPA con dos recursos
  adicionales claramente separados:
</p>
<ul class="lista-util">
  <li>Un <strong>buscador en vivo en paralelo</strong> sobre 10 tiendas online oficiales y folletos PDF vigentes procesados automáticamente.</li>
  <li>Accesos directos a los <strong>catálogos y revistas oficiales</strong> de supermercados y tiendas de electrodomésticos.</li>
</ul>

<h2>¿Puede haber diferencias entre el precio publicado y la góndola?</h2>
<p>
  Sí, ocasionalmente puede existir un desfase horario (si el supermercado cambió el cartel a media mañana después de enviar su
  archivo de la madrugada), falta de stock o un error de carga del propio comercio. En ese caso siempre rige lo exhibido en
  góndola —y si en caja te cobran de más, podés seguir los pasos de nuestra guía sobre
  <a href="/guias/reclamo-diferencia-precio-gondola-caja/">cómo reclamar diferencias entre góndola y caja</a>.
</p>

<h2>¿Menor Precio tiene vínculo con el Estado o con los supermercados?</h2>
<p>
  No. <strong>Menor Precio es un proyecto independiente</strong> que procesa datos públicos abiertos (publicados bajo licencia
  CC BY 2.5 AR) y facilita su consulta rápida por localidad, categoría, código de barras y estadísticas descargables. No cobramos
  comisiones a los supermercados ni alteramos el orden de los precios: siempre se muestran de menor a mayor.
</p>
""",
    },
]

# Textos editoriales únicos por categoría para aportar valor y contexto en cada página /precios/<rubro>/
TEXTOS_CATEGORIA: dict[str, dict] = {
    "almacen": {
        "titulo": "Cómo ahorrar en productos de almacén",
        "texto": (
            "Almacén concentra la mayor cantidad de referencias del supermercado (aceites, yerba, fideos, arroz, harinas, "
            "azúcar, café y conservas) y también algunas de las brechas más amplias entre locales chicos e hipermercados. "
            "Al comparar productos secos, revisá siempre el precio por kilogramo o litro: envases muy parecidos pueden traer "
            "400 g frente a 500 g. Para compras mensuales de no perecederos, aprovechar descuentos reales desde 25% suele "
            "impactar fuerte en el gasto total del mes."
        ),
        "guia_slug": "precio-por-kilo-litro-y-reduflacion",
        "guia_titulo": "Precio por kilo o litro y «reduflación»: cómo detectar envases que achican contenido",
    },
    "bebidas": {
        "titulo": "Claves para comparar precios de bebidas",
        "texto": (
            "En gaseosas, aguas, jugos, cervezas y vinos las diferencias entre cadenas son muy marcadas porque las marcas "
            "alternan semanas de promoción fuerte en distintos supermercados. Prestá atención al formato: los envases "
            "retornables y las presentaciones de 2,25 L o 3 L suelen ofrecer un costo por litro mucho menor que latas o "
            "botellas chicas, salvo cuando estas últimas entran en un 2×1 o 3×2 genuino."
        ),
        "guia_slug": "como-calcular-promociones-supermercado",
        "guia_titulo": "Cómo calcular si conviene un 2do al 50%, 3×2 o descuento directo",
    },
    "carne_fresca": {
        "titulo": "Cómo leer los precios de carne fresca por kilo",
        "texto": (
            "Agrupamos más de 50 cortes de vacuno, cerdo, pollo y cordero normalizados por kilogramo para que puedas "
            "comparar directo entre cadenas y sucursales de tu localidad sin perderte entre cientos de códigos internos "
            "de balanza. Al elegir corte, considerá el rendimiento real (con o sin hueso) y evaluá alternativas rendidoras "
            "como paleta, roast beef, carré o bondiola de cerdo y pata y muslo."
        ),
        "guia_slug": "guia-cortes-de-carne-ahorrar-por-kilo",
        "guia_titulo": "Guía de cortes de carne en Argentina: equivalencias y cómo ahorrar por kilo",
    },
    "carnes": {
        "titulo": "Consejos para carnes envasadas, fiambres y pescados",
        "texto": (
            "Esta sección reúne hamburguesas, milanesas listas, salchichas, fiambres feteados y pescados envasados con código "
            "de barras EAN. Como los paquetes varían mucho en gramaje (por ejemplo 120 g, 150 g o 320 g), comparar el precio "
            "por kilo contra el corte fresco o el fiambre al peso en mostrador suele revelar ahorros importantes."
        ),
        "guia_slug": "guia-cortes-de-carne-ahorrar-por-kilo",
        "guia_titulo": "Guía de cortes de carne en Argentina: equivalencias y cómo ahorrar por kilo",
    },
    "lacteos": {
        "titulo": "Qué tener en cuenta al comprar lácteos",
        "texto": (
            "Leche, yogures, manteca, crema y quesos son productos de compra frecuente y vencimiento corto. Muchas cadenas "
            "publican descuentos agresivos en 2da unidad al 50% o 3×2 en yogures y postres: verificá siempre la fecha de "
            "vencimiento antes de llevar volumen y compará la leche en sachet contra el envase larga vida (UAT), que a veces "
            "cuesta lo mismo cuando entra en promoción."
        ),
        "guia_slug": "como-calcular-promociones-supermercado",
        "guia_titulo": "Cómo calcular si conviene un 2do al 50%, 3×2 o descuento directo",
    },
    "higiene": {
        "titulo": "Por qué conviene comparar higiene y perfumería",
        "texto": (
            "Shampoo, desodorantes, pasta dental, jabones, protección femenina y cremas registran históricamente algunas de "
            "las mayores brechas porcentuales de todo el supermercado. Como son artículos que no vencen rápido, conviene "
            "monitorear su mediana de mercado y reponer cuando aparecen rebajas reales del 30% o más."
        ),
        "guia_slug": "brechas-de-precios-entre-supermercados-y-provincias",
        "guia_titulo": "Por qué un mismo producto puede costar el doble según el supermercado",
    },
    "limpieza": {
        "titulo": "Cómo comparar productos de limpieza sin pagar de más",
        "texto": (
            "En detergentes, jabones para la ropa, suavizantes, lavandinas y papel higiénico el formato cambia todo: "
            "un repuesto económico o un producto concentrado suele costar entre 25% y 40% menos por lavado que la botella "
            "rígida tradicional. En papel higiénico y rollos de cocina, mirá siempre la cantidad total de metros o paños "
            "del paquete y no solo la cantidad de rollos."
        ),
        "guia_slug": "precio-por-kilo-litro-y-reduflacion",
        "guia_titulo": "Precio por kilo o litro y «reduflación»: cómo detectar envases que achican contenido",
    },
    "panificados": {
        "titulo": "Consejos para panificados, galletitas y facturas",
        "texto": (
            "Pan lactal, tostadas, budines y galletitas son rubros donde la reduflación impacta con frecuencia mediante "
            "pequeños cambios de peso en los paquetes. Revisá el gramaje exacto en el nombre del producto y compará el "
            "precio de lista contra las marcas propias de cada cadena, que en pan de molde y galletitas básicas suelen "
            "ofrecer brechas significativas."
        ),
        "guia_slug": "precio-por-kilo-litro-y-reduflacion",
        "guia_titulo": "Precio por kilo o litro y «reduflación»: cómo detectar envases que achican contenido",
    },
    "congelados": {
        "titulo": "Cómo evaluar precios en congelados",
        "texto": (
            "Papas prefritas, pizzas, empanadas, verduras congeladas y helados tienen una dispersión amplia entre marcas "
            "líderes y marcas propias de supermercado. Al elegir verduras congeladas, recordá que ya vienen limpias y sin "
            "desperdicio (100% aprovechables), lo que en contraestación muchas veces las vuelve más económicas por porción "
            "que el producto fresco."
        ),
        "guia_slug": "como-armar-compra-inteligente-canasta-basica",
        "guia_titulo": "Cómo organizar la compra mensual y semanal para gastar hasta 25% menos",
    },
    "frutas_verduras": {
        "titulo": "Frutas y verduras: estacionalidad y comparación por zona",
        "texto": (
            "Los productos frescos envasados y de verdulería en supermercados varían semana a semana según cosecha, clima "
            "y logística regional. Elegir frutas y verduras de estación y verificar los precios en tu localidad con el "
            "selector superior ayuda a detectar cuándo conviene llevarlos en el súper o en la verdulería del barrio."
        ),
        "guia_slug": "como-armar-compra-inteligente-canasta-basica",
        "guia_titulo": "Cómo organizar la compra mensual y semanal para gastar hasta 25% menos",
    },
    "bebes": {
        "titulo": "Cómo ahorrar en pañales y productos para bebés",
        "texto": (
            "En pañales descartables y toallitas húmedas la clave es dividir siempre el precio del paquete por la cantidad "
            "exacta de unidades (los packs «mega» o «hiper» no siempre ganan si el pack mediano está en oferta). Como los "
            "tallles cambian rápido, conviene stockearse solo cuando el precio unitario cae claramente debajo de la mediana."
        ),
        "guia_slug": "como-calcular-promociones-supermercado",
        "guia_titulo": "Cómo calcular si conviene un 2do al 50%, 3×2 o descuento directo",
    },
    "mascotas": {
        "titulo": "Claves para comprar alimento balanceado",
        "texto": (
            "El alimento seco para perros y gatos muestra diferencias importantes por kilogramo entre bolsas chicas (1,5 kg "
            "a 3 kg) y bolsas grandes (8 kg a 21 kg). Al comparar marcas, verificá además la tabla nutricional y el nivel "
            "de proteína: un alimento de mayor rendimiento puede requerir menos gramos diarios por mascota."
        ),
        "guia_slug": "precio-por-kilo-litro-y-reduflacion",
        "guia_titulo": "Precio por kilo o litro y «reduflación»: cómo detectar envases que achican contenido",
    },
    "electro": {
        "titulo": "Cómo comparar electrodomésticos con criterio",
        "texto": (
            "En televisores, heladeras, lavarropas y pequeños electrodomésticos conviene comparar siempre por código exacto "
            "de modelo y contrastar el precio de supermercado contra casas especializadas como Frávega, Naldo y Cetrogar. "
            "Recordá verificar si las «cuotas sin interés» tienen recargo oculto frente al precio de contado."
        ),
        "guia_slug": "como-comparar-electrodomesticos-contado-cuotas",
        "guia_titulo": "Cómo comparar electrodomésticos: contado, cuotas sin interés y tiendas especializadas",
    },
    "bazar": {
        "titulo": "Consejos para compras de bazar y cocina",
        "texto": (
            "Utensilios, tuppers, termos, vasos y ollas suelen tener precios muy dispares entre cadenas según campañas "
            "estacionales (vuelta a clases, Día de la Madre, fiestas). Consultar la mediana nacional antes de comprar te "
            "evita pagar sobreprecios de temporada."
        ),
        "guia_slug": "brechas-de-precios-entre-supermercados-y-provincias",
        "guia_titulo": "Por qué un mismo producto puede costar el doble según el supermercado",
    },
    "textil": {
        "titulo": "Comparación en textil y blanquería del hogar",
        "texto": (
            "Toallas, sábanas, repasadores e indumentaria básica de supermercado suelen entrar en liquidaciones fuertes "
            "al cierre de cada estación. Revisá la composición de la tela (algodón vs. mezcla sintética) y las medidas "
            "exactas al comparar dos productos de distinto precio."
        ),
        "guia_slug": "como-calcular-promociones-supermercado",
        "guia_titulo": "Cómo calcular si conviene un 2do al 50%, 3×2 o descuento directo",
    },
    "construccion": {
        "titulo": "Cómo comparar ferretería y artículos del hogar",
        "texto": (
            "Lámparas LED, pilas, prolongadores, cintas y herramientas básicas tienen amplia dispersión entre "
            "hipermercados y ferreterías. En pilas y lámparas LED, los packs múltiples en promoción suelen reducir "
            "el precio por unidad entre un 20% y un 35%."
        ),
        "guia_slug": "brechas-de-precios-entre-supermercados-y-provincias",
        "guia_titulo": "Por qué un mismo producto puede costar el doble según el supermercado",
    },
}
