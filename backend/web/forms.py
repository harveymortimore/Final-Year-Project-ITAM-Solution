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

class AssetCreateForm(forms.ModelForm):
    class Meta:
        model = Asset
        fields = [
            "asset_tag",
            "serial_number",
            "category",
            "manufacturer",
            "model",
            "hostname",
            "current_site",
            "notes",
        ]
        labels = {"current_site": "Site"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["current_site"].queryset = Site.objects.filter(is_active=True)

class RepairReturnForm(AssetActionForm):
    return_to = forms.ChoiceField(label="Where is it going?", widget=forms.RadioSelect)
    field_order = ["return_to", "to_site", "notes"]

    def __init__(self, *args, previous_custodian=None, **kwargs):
        super().__init__(*args, **kwargs)
        if previous_custodian:
            self.fields["return_to"].choices = [
                ("custodian", f"Back to {previous_custodian.full_name}"),
                ("stock", "Return to stock"),
            ]
        else:
            del self.fields["return_to"]