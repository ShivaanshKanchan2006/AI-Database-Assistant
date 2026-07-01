from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import EmployeeUser, Role, AuditLog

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

# Register AuditLog model with Django admin site.
@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    # List view config.
    list_display = ("timestamp", "user", "execution_status", "short_prompt")
    list_filter = ("timestamp", "execution_status")
    search_fields = ("nl_prompt", "generated_sql", "user__username", "error_message")

    # Detail view config.
    readonly_fields = (
        "timestamp", 
        "user",
        "execution_status",
        "nl_prompt",
        "generated_sql",
        "error_message"
    )

    def short_prompt(self, obj):
        if len(obj.nl_prompt) > 60:
            return f"{obj.nl_prompt[:60]}..."
        return obj.nl_prompt
    
    short_prompt.short_description = "User Prompt"

    # Enforce Immutability of logs.
    def has_add_permission(self, request):
        return False
    
    def has_change_permission(self, request, obj = None):
        return False
    
    def has_delete_permission(self, request, obj = None):
        return False