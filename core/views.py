import json
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.shortcuts import render
from django.utils.timezone import localtime

from .connectors.postgres import PostgresConnector
from .connectors.validator import SecurityException
from .ai.orchestrator import AIOrchestrator
from .models import AuditLog

# ONLY FOR TESTING
DB_URI = "DATABASE_URI_REMOVED"

# ONLY FOR TESTING
#@login_required
@csrf_exempt
@require_POST
def execute_ai_query(request):
    # Expectes a JSON payload: {"user_query": "..."}
    user_question = ""
    generated_sql = ""

    try:
        body = json.loads(request.body)
        user_question = body.get("user_query", "")

        if not user_question:
            return JsonResponse({"error": "No query provided."}, status = 400)
        
        # Retrieve User Permissions
        #user = request.user
        #allowed_tables = user.get_allowed_tables()
        # ONLY FOR TESTING
        allowed_tables = {"parts_master",}
        if not allowed_tables:
            return JsonResponse({"error": "User has no table access permissions."}, status = 403)
        
        # Instantiate the connector.
        connector = PostgresConnector(connection_uri = DB_URI)
        # Sending query to LLM to generate raw sql.
        generated_sql = AIOrchestrator.generate_sql(user_query = user_question, connector = connector, allowed_tables = allowed_tables)
        # Execute (Validation in inside the connector)
        columns, rows = connector.execute_query(query = generated_sql, allowed_tables = allowed_tables)
        
        # Log Success
        AuditLog.objects.create(
            user = request.user if request.user.is_authenticated else None,
            nl_prompt = user_question,
            generated_sql = generated_sql,
            execution_status = AuditLog.STATUS_SUCCESS
        )

        # Return structured results.
        return JsonResponse({
            "status": "success",
            "generated_sql": generated_sql,
            "data": {
                "columns": columns,
                "rows": rows,
                "row_count": len(rows)
            }
        }, status = 200)
    
    except SecurityException as se:
        # Catch custom AST/RBAC validation errors.
        error_msg = str(se)

        if user_question:
            AuditLog.objects.create(
                user = request.user if request.user.is_authenticated else None,
                nl_prompt = user_question,
                generated_sql = generated_sql,
                execution_status = AuditLog.STATUS_BLOCKED,
                error_message = error_msg
            )

        return JsonResponse({
            "error": "Security Violation",
            "details": error_msg
        },  status = 403)
    
    except Exception as e:
        # Catch generic errors.
        error_msg = str(e)
        
        if user_question:
            AuditLog.objects.create(
                user = request.user if request.user.is_authenticated else None,
                nl_prompt = user_question,
                generated_sql = generated_sql,
                execution_status = AuditLog.STATUS_ERROR,
                error_message = error_msg
            )

        return JsonResponse({
            "error": "Execution Failed",
            "details": error_msg
        }, status = 500)

def query_dashboard(request):
    # Render the main frontend UI.
    return render(request, "core/dashboard.html")

@require_GET
def get_query_history(request):
    try:
        # logs = AuditLog.objects.filter(user = request.user, execution_status = AuditLog.STATUS_SUCCESS).order_by("-timestamp")[:10]
        logs = AuditLog.objects.filter(execution_status = AuditLog.STATUS_SUCCESS).order_by("-timestamp")[:10]

        history_data = [
            {
                "id": log.id,
                "prompt": log.nl_prompt,
                "time": localtime(log.timestamp).strftime("%b %d, %H:%M")
            }
            for log in logs
        ]

        return JsonResponse({
            "status": "success",
            "history": history_data
        }, status = 200)
    
    except Exception as e:
        return JsonResponse({"error": str(e)}, status = 500)