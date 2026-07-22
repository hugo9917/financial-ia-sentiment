{#
    Límite de un intervalo de confianza del 95% para un coeficiente de
    correlación de Pearson, vía la transformación z de Fisher.

    Por qué Fisher y no algo más simple: la distribución muestral de r no es
    normal (está acotada en [-1, 1] y sesgada cerca de los extremos). Fisher
    transforma r a un espacio aproximadamente normal con z = atanh(r), arma el
    intervalo ahí (± 1.96·SE, con SE = 1/√(n-3)), y lo devuelve con tanh. Es el
    método estándar y se calcula entero en SQL: Postgres tiene atanh y tanh.

    Que el intervalo excluya el 0 es equivalente a rechazar H0: ρ=0 al 5%, así
    que estos límites dan la prueba de significancia sin aproximar p-values.

    Args:
      r_expr: expresión con el coeficiente r.
      n_expr: expresión con el número de pares usados en el cálculo.
      bound:  'lower' o 'upper'.
#}

{% macro fisher_ci_bound(r_expr, n_expr, bound) %}
    {%- set op = '-' if bound == 'lower' else '+' -%}
    case
        when {{ n_expr }} > 3
             and {{ r_expr }} is not null
             and abs({{ r_expr }}) < 1
        then tanh(
            atanh({{ r_expr }}) {{ op }} 1.959964 / sqrt(({{ n_expr }})::numeric - 3)
        )
    end
{% endmacro %}
