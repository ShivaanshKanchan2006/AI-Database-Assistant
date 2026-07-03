async function executeAIQuery() {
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