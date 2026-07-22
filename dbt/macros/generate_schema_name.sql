{#
    Override del comportamiento por defecto de dbt.

    Por defecto dbt concatena el schema del target con el custom schema, lo que
    produce nombres como `public_marts`. Aca se usa el custom schema tal cual,
    de modo que los modelos aterrizan en `staging` y `marts`, que es lo que el
    backend consulta por nombre.

    Los modelos sin custom schema definido caen en el schema del target.
#}

{% macro generate_schema_name(custom_schema_name, node) -%}

    {%- set default_schema = target.schema -%}

    {%- if custom_schema_name is none -%}

        {{ default_schema }}

    {%- else -%}

        {{ custom_schema_name | trim }}

    {%- endif -%}

{%- endmacro %}
