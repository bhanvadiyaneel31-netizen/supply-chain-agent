let categoryChart = null;
let riskChart = null;
let currentFilter = "all";
let currentFlaggedOnly = false;
let allArticles = [];

// Helper function to format last run time
function formatLastRun(dateStr) {
    if (!dateStr) return "Never";
    try {
        const date = new Date(dateStr);
        if (isNaN(date.getTime())) return "Never";
        
        const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        const day = date.getDate();
        const month = months[date.getMonth()];
        
        let hours = date.getHours();
        const minutes = String(date.getMinutes()).padStart(2, '0');
        const ampm = hours >= 12 ? 'PM' : 'AM';
        hours = hours % 12;
        hours = hours ? hours : 12; 
        
        return `${day} ${month}, ${hours}:${minutes} ${ampm}`;
    } catch (e) {
        return "Never";
    }
}

// Helper function to format category display name
function formatCategory(cat) {
    const mapping = {
        "port_strike": "Port Strike",
        "weather_event": "Weather Event",
        "price_spike": "Price Spike",
        "factory_shutdown": "Factory Shutdown",
        "no_disruption": "No Disruption"
    };
    return mapping[cat] || cat;
}

// Function 1: fetchStats()
async function fetchStats() {
    try {
        const response = await fetch('/api/stats');
        if (!response.ok) throw new Error("Failed to fetch statistics");
        const data = await response.json();
        
        document.getElementById("stat-total").textContent = data.total_articles ?? 0;
        document.getElementById("stat-flagged").textContent = data.flagged_count ?? 0;
        
        const avgRisk = data.avg_risk_score !== undefined ? parseFloat(data.avg_risk_score).toFixed(1) : "0.0";
        document.getElementById("stat-avg-risk").textContent = avgRisk;
        
        document.getElementById("stat-last-run").textContent = formatLastRun(data.last_run);
        
        updateCategoryChart(data.category_breakdown || {});
    } catch (e) {
        console.error("Error fetching statistics:", e);
    }
}

// Function 2: updateCategoryChart(breakdown)
function updateCategoryChart(breakdown) {
    const canvas = document.getElementById("categoryChart");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    
    if (categoryChart) {
        categoryChart.destroy();
    }
    
    const categories = ["port_strike", "weather_event", "price_spike", "factory_shutdown", "no_disruption"];
    const labels = ["Port Strike", "Weather Event", "Price Spike", "Factory Shutdown", "No Disruption"];
    const colors = ["#2563EB", "#0F766E", "#B45309", "#6D28D9", "#9CA3AF"];
    
    const dataValues = categories.map(cat => breakdown[cat] || 0);
    
    categoryChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: dataValues,
                backgroundColor: colors,
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: {
                        boxWidth: 12,
                        padding: 8,
                        font: {
                            size: 11
                        }
                    }
                }
            }
        }
    });
}

// Function 3: fetchArticles(category, flaggedOnly)
async function fetchArticles(category, flaggedOnly) {
    try {
        let url = '/api/articles';
        const params = [];
        if (category && category !== 'all') {
            params.push(`category=${encodeURIComponent(category)}`);
        }
        if (flaggedOnly) {
            params.push('flagged=true');
        }
        if (params.length > 0) {
            url += '?' + params.join('&');
        }
        
        const response = await fetch(url);
        if (!response.ok) throw new Error("Failed to fetch articles list");
        const data = await response.json();
        
        const articles = data.articles || [];
        allArticles = articles;
        
        renderArticleTable(articles);
        updateRiskChart(articles);
    } catch (e) {
        console.error("Error fetching articles list:", e);
        const body = document.getElementById("articles-body");
        if (body) {
            body.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--red);">Error loading articles: ${e.message}</td></tr>`;
        }
    }
}

// Function 4: renderArticleTable(articles)
function renderArticleTable(articles) {
    const body = document.getElementById("articles-body");
    if (!body) return;
    body.innerHTML = "";
    
    if (articles.length === 0) {
        body.innerHTML = `<tr><td colspan="6" style="text-align: center; padding: 24px; color: var(--gray);">No articles found.</td></tr>`;
        return;
    }
    
    articles.forEach(article => {
        const score = article.risk_score !== undefined ? article.risk_score : 0;
        
        // Risk dot logic
        let dotClass = "green";
        if (score >= 70) {
            dotClass = "red";
        } else if (score >= 40) {
            dotClass = "yellow";
        }
        
        const riskDot = `<span class="risk-dot ${dotClass}" title="Score: ${score}"></span>`;
        
        // Truncate title
        const rawTitle = article.title || "No Title";
        const cleanTitle = rawTitle.replace(/"/g, '&quot;');
        const truncatedTitle = rawTitle.length > 70 ? rawTitle.slice(0, 70) + "..." : rawTitle;
        const titleHTML = `<span title="${cleanTitle}">${truncatedTitle}</span>`;
        
        // Category badge
        const cat = article.category || "no_disruption";
        const catBadge = `<span class="badge badge-${cat}">${formatCategory(cat)}</span>`;
        
        // Source and Time
        const source = article.source || "Unknown";
        const relativeTime = getRelativeTime(article.published_at);
        
        // Risk bar
        const riskBarHTML = getRiskBarHTML(score);
        
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td style="text-align: center;">${riskDot}</td>
            <td>${titleHTML}</td>
            <td>${catBadge}</td>
            <td>${source}</td>
            <td>${riskBarHTML}</td>
            <td>${relativeTime}</td>
        `;
        body.appendChild(tr);
    });
}

// Function 5: getRiskBarHTML(score)
function getRiskBarHTML(score) {
    let color = '#15803D';
    if (score >= 70) {
        color = '#DC2626';
    } else if (score >= 40) {
        color = '#B45309';
    }
    return `
      <div>
        <div style="font-weight: 600; font-size: 13px; margin-bottom: 2px;">${score}</div>
        <div class="risk-bar">
          <div class="risk-fill" style="width: ${score}%; background-color: ${color};"></div>
        </div>
      </div>
    `;
}

// Function 6: getRelativeTime(dateStr)
function getRelativeTime(dateStr) {
    if (!dateStr) return "just now";
    const date = new Date(dateStr);
    if (isNaN(date.getTime())) return "just now";
    
    const now = new Date();
    const diffMs = now - date;
    const diffMin = Math.floor(diffMs / 60000);
    
    if (diffMin < 1) {
        return "just now";
    }
    if (diffMin < 60) {
        return `${diffMin}m ago`;
    }
    
    const diffHours = Math.floor(diffMin / 60);
    if (diffHours < 24) {
        return `${diffHours}h ago`;
    }
    
    const diffDays = Math.floor(diffHours / 24);
    return `${diffDays}d ago`;
}

// Function 7: fetchRunLogs()
async function fetchRunLogs() {
    try {
        const response = await fetch('/api/run-logs');
        if (!response.ok) throw new Error("Failed to fetch execution logs");
        const data = await response.json();
        
        const logs = data.logs || [];
        const body = document.getElementById("logs-body");
        if (!body) return;
        body.innerHTML = "";
        
        // Show last 10 logs
        const displayLogs = logs.slice(0, 10);
        
        if (displayLogs.length === 0) {
            body.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--gray); padding: 16px;">No logs found.</td></tr>`;
            return;
        }
        
        displayLogs.forEach(log => {
            const runAt = log.run_at ? new Date(log.run_at).toLocaleString() : "Unknown";
            const statusBadge = log.status === "success" 
                ? `<span class="badge badge-success">✓ success</span>` 
                : `<span class="badge badge-error">✗ error</span>`;
                
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${runAt}</td>
                <td>${log.articles_fetched !== undefined ? log.articles_fetched : "-"}</td>
                <td>${log.new_articles !== undefined ? log.new_articles : "-"}</td>
                <td>${log.classified_count !== undefined ? log.classified_count : "-"}</td>
                <td>${log.flagged_count !== undefined ? log.flagged_count : "-"}</td>
                <td>${statusBadge}</td>
            `;
            body.appendChild(tr);
        });
    } catch (e) {
        console.error("Error fetching execution logs:", e);
        const body = document.getElementById("logs-body");
        if (body) {
            body.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--red); padding: 16px;">Error loading history: ${e.message}</td></tr>`;
        }
    }
}

// Function 8: triggerPipeline()
function triggerPipeline() {
    const btn = document.getElementById("trigger-btn");
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = "Running...";
    
    fetch('/api/trigger-run', { method: 'POST' })
        .then(response => {
            if (!response.ok) throw new Error("Failed to manually start pipeline run");
            alert("Pipeline triggered! Results in ~30 seconds.");
            
            setTimeout(() => {
                btn.disabled = false;
                btn.textContent = "▶ Run Pipeline Now";
            }, 30000);
            
            setTimeout(() => {
                fetchAll();
            }, 35000);
        })
        .catch(e => {
            alert("Error triggering pipeline: " + e.message);
            btn.disabled = false;
            btn.textContent = "▶ Run Pipeline Now";
        });
}

// Function 9: setupFilters()
function setupFilters() {
    const buttons = document.querySelectorAll(".filter-btn");
    buttons.forEach(btn => {
        btn.addEventListener("click", () => {
            buttons.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            
            const category = btn.getAttribute("data-category");
            if (category === "high_risk") {
                currentFlaggedOnly = true;
                currentFilter = "all";
            } else {
                currentFlaggedOnly = false;
                currentFilter = category;
            }
            fetchArticles(currentFilter, currentFlaggedOnly);
        });
    });
}

// Function 10: fetchAll()
async function fetchAll() {
    await Promise.all([
        fetchStats(),
        fetchArticles(currentFilter, currentFlaggedOnly),
        fetchRunLogs()
    ]);
    
    // Update last updated timestamp on dashboard UI
    const lastUpdatedEl = document.getElementById("last-updated");
    if (lastUpdatedEl) {
        const now = new Date();
        lastUpdatedEl.textContent = now.toLocaleTimeString();
    }
}

// Function 11: updateRiskChart(articles)
function updateRiskChart(articles) {
    const canvas = document.getElementById("riskChart");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    
    let low = 0, medium = 0, high = 0;
    
    articles.forEach(art => {
        const score = art.risk_score;
        if (score === undefined || score === null) return;
        if (score < 40) {
            low++;
        } else if (score < 70) {
            medium++;
        } else {
            high++;
        }
    });
    
    if (riskChart) {
        riskChart.destroy();
    }
    
    riskChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: ['Low (0-39)', 'Medium (40-69)', 'High (70-100)'],
            datasets: [{
                label: 'Articles Count',
                data: [low, medium, high],
                backgroundColor: ['#15803D', '#B45309', '#DC2626'],
                borderWidth: 1,
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: false
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        precision: 0
                    }
                }
            }
        }
    });
}

// Initialize on DOMContentLoaded
document.addEventListener("DOMContentLoaded", async () => {
    // Setup filter event listeners
    setupFilters();
    
    // Setup manual trigger click listener
    const triggerBtn = document.getElementById("trigger-btn");
    if (triggerBtn) {
        triggerBtn.addEventListener("click", triggerPipeline);
    }
    
    // Perform initial sync of statistics, articles and history logs
    await fetchAll();
    
    // Hide the loading overlay by fading it out
    const overlay = document.getElementById("loading-overlay");
    if (overlay) {
        overlay.classList.add("fade-out");
    }
    
    // Run full dashboard refresh cycle every 60 seconds
    setInterval(fetchAll, 60000);
});
