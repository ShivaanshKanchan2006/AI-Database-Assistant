from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import EmployeeUser, Role

# Register Role model with Django admin site.
@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name",)

# Register EmployeeUser model with Django admin site.
@admin.register(EmployeeUser)
class EmployeeUserAdmin(UserAdmin):
    # Add custom fields to Django admin fieldsets.
    fieldsets = UserAdmin.fieldsets + (
        (
            "Company Info", 
            {
                "fields": ("employee_id", "roles")
            }
        ),
    )
    # Ensure they show up when creating a user
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Company Info", 
            {
                "fields": ("employee_id", "roles")
            }
        ),
    )
    list_display = ("username", "email", "employee_id", "is_staff")
    filter_horizontal = ("roles",)