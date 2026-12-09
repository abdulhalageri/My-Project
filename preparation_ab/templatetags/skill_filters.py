from django import template

register = template.Library()


@register.filter
def split_skills(value):
    if not value:
        return []

    return [
        skill.strip()
        for skill in value.split(",")
        if skill.strip()
    ]