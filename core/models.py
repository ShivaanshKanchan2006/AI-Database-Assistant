from django.db import models
from django.contrib.auth.models import AbstractUser
from typing import Set

class Role(models.Model):
    # Represents a company role. 
    # Maps directly to roles defined in the company's central system.
    name = models.CharField(max_length = 50, unique = True)
    description = models.TextField(blank = True)

    # JSONField for easy role access update without running db migration.
    permissions = models.JSONField(default = dict)

    def __str__(self) -> str:
        return self.name
    
class EmployeeUser(AbstractUser):
    # Custom user model.
    employee_id = models.CharField(max_length = 20, unique = True, null = True, blank = True)
    roles = models.ManyToManyField(Role, related_name = "users", blank = True)

    def get_allowed_tables(self) -> Set[str]:
        # Aggregates all allowed tables for user's roles.
        # Empty set if no permissions.
        allowed_tables = set()
        for role in self.roles.all():
            perms = role.permissions.get("allowed_tables", [])
            allowed_tables.update(perms)
        return allowed_tables