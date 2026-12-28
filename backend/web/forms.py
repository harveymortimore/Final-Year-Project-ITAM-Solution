from django import forms

from inventory.models import Asset, Site, Custodian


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

class HandoverForm(forms.Form):
    to_custodian = forms.ModelChoiceField(
        label="Hand over to",
        queryset=Custodian.objects.filter(
            employment_status=Custodian.EmploymentStatus.ACTIVE
        ),
    )
    to_site = forms.ModelChoiceField(
        label="New site",
        queryset=Site.objects.filter(is_active=True),
        empty_label="Keep current site",
        required=False,
    )
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)

class AssetActionForm(forms.Form):
    to_site=  forms.ModelChoiceField(
        label="New site",
        queryset=Site.objects.filter(is_active=True),
        empty_label="Keep current site",
        required=False,
    )
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)

class DecommissionForm(forms.Form):
    disposal_reference = forms.CharField(label="Disposal reference", max_length=100)
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)

class ReasonForm(forms.Form):
    notes = forms.CharField(
        label="What happened?", widget=forms.Textarea(attrs={"rows": 3})
    )