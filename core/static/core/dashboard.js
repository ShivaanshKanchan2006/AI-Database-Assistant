document.addEventListener("DOMContentLoaded", fetchHistory);

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie != "") {
        console.log(document.cookie);
        const cookies = document.cookie.split(";");
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();

            if (cookie.substring(0, name.length + 1) === (name + "=")) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

async function fetchHistory() {
    const container = document.getElementById("historyContainer");
    try{
        const response = await fetch('/api/query-history/');
        const data = await response.json();
        if (data.status === "success" && data.history.length > 0) {
            container.innerHTML = "";
            data.history.forEach(log => {
                const item = document.createElement("div");
                item.className = "history-item";
                item.onclick = () => reRunQuery(log.prompt);

                item.innerHTML = `
                    <div class = "history-time"> ${log.time} </div>
                    <div class = "history-prompt"> ${log.prompt} </div>
                `;
                container.appendChild(item);
            });
        }
        else {
            container.innerHTML = '<p style = "color: #888;"> No successful queries yet. </p>';
        }
    }
    catch (error) {
        container.innerHTML = '<p style = "color: red;"> Failed to load history. </p>';
    }
}

function reRunQuery(promptText) {
    const input = document.getElementById("nlQuery");
    input.value = promptText;
    executeAIQuery();
}

async function executeAIQuery() {
    const csrftoken = getCookie("csrftoken");
    const question = document.getElementById("nlQuery").value;
    const btn = document.getElementById("askBtn");
    const loading = document.getElementById("loading");
    const sqlContainer = document.getElementById("sqlContainer");
    const resultContainer = document.getElementById("resultContainer");

    if (!question) return;

    // UI Reset
    btn.disabled = true;
    loading.style.display = 'block';
    sqlContainer.style.display = "none";
    resultContainer.innerHTML = "";

    try {
        const response = await fetch('/api/execute-query/', {
            method: "POST",
            headers: {
                'Content-type': 'application/json',
                'X-CSRFToken': csrftoken
            },
            body: JSON.stringify({user_query: question})
        });

        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "An unknown error occurred.");
        }

        // Display generated SQL
        sqlContainer.textContent = "Executed SQL:\n" + data.generated_sql;
        sqlContainer.style.display = "block";
        
        // Render the Data Table
        if (data.data && Object.keys(data.data).length > 1 && data.data.rows.length > 0) {
            renderTable(data.data.columns, data.data.rows, resultContainer);
        }
        else {
            resultContainer.innerHTML = "<p> No Result found for this query. </p>";
        }
        await fetchHistory();
    }
    catch (error) {
        resultContainer.innerHTML = `<p class = "error"> Execution Blocked: ${error.message} </p>`;
    }
    finally {
        btn.disabled = false;
        loading.style.display = "none";
    }
}

function renderTable(columns, rows, container){
    let html = "<table><thead><tr>";
    columns.forEach(col => {
        html += `<th> ${col} </th>`
    });
    html += "</tr></thead><tbody>"

    rows.forEach(row => {
        html += "<tr>"
        columns.forEach(col => {
            html += `<td> ${row[col] !== null ? row[col] : "<em> null </em>"} </td>`;
        });
        html += "</tr>";
    });
    html += "</tbody></table>";

    container.innerHTML = html;
}