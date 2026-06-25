import json
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

from .connectors.postgres import PostgresConnector
from .connectors.validator import SecurityException

# ONLY FOR TESTING
DB_URI = "DATABASE_URI_REMOVED"

# ONLY FOR TESTING
#@login_required
@csrf_exempt
@require_POST
def execute_ai_query(request):
    # Expectes a JSON payload: {"generated_sql": "Select * from ..."}
    try:
        body = json.loads(request.body)
        raw_sql = body.get("generated_sql", "")

        if not raw_sql:
            return JsonResponse({"error": "No SQL provided."}, status = 400)
        
        # Retrieve User Permissions
        user = request.user
        #allowed_tables = user.get_allowed_tables()
        # ONLY FOR TESTING
        allowed_tables = {"parts_master",}
        if not allowed_tables:
            return JsonResponse({"error": "User has no table access permissions."}, status = 403)
        
        # Instantiate the connector.
        connector = PostgresConnector(connection_uri = DB_URI)

        # Execute (Validation in inside the connector)
        columns, rows = connector.execute_query(query = raw_sql, allowed_tables = allowed_tables)

        # Return structured results.
        return JsonResponse({
            "status": "success",
            "data": {
                "columns": columns,
                "rows": rows,
                "row_count": len(rows)
            }
        }, status = 200)
    
    except SecurityException as se:
        # Catch custom AST/RBAC validation errors.
        return JsonResponse({
            "error": "Security Violation",
            "details": str(se)
        },  status = 403)
    
    except Exception as e:
        # Catch generic errors.
        return JsonResponse({
            "error": "Execution Failed",
            "details": str(e)
        }, status = 500)