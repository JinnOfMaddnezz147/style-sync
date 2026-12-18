from django.db import migrations

CORE = [("skin", "Skincare", 10), ("hair", "Haircare", 20), ("hairstyle", "Hairstyle", 30), ("makeup", "Makeup", 40),
        ("colour", "Colour analysis / colouring", 50), ("fashion", "Fashion & styling", 60), ("other", "Other", 90)]


def seed(apps, schema_editor):
    ServiceCategory = apps.get_model("salon", "ServiceCategory")
    for slug, name, order in CORE:
        ServiceCategory.objects.get_or_create(slug=slug, defaults={"name": name, "sort_order": order})


class Migration(migrations.Migration):
    dependencies = [("salon", "0002_servicecategory_sitecontent_alter_service_category")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
