from django import forms

from inventory.models import Asset, Site


class AssetFilterForm(forms.Form):
    q = forms.CharField(label="Search", required=False)
    status = forms.ChoiceField(
        choices=[("", "All statuses"), *Asset.LifecycleStatus.choices],
        required=False,
    )
    category = forms.ChoiceField(
        choices=[("", "All categories"), *Asset.Category.choices],
        required=False,
    )
    site = forms.ModelChoiceField(
        queryset=Site.objects.all(),
        empty_label="All sites",
        required=False,
    )