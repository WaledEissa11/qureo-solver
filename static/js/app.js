const menuBtn = document.getElementById("menuBtn");
const sidebar = document.querySelector(".sidebar");

menuBtn?.addEventListener("click", () => {
    sidebar?.classList.toggle("open");
});

document.addEventListener("click", (event) => {
    if (
        window.innerWidth <= 850 &&
        sidebar?.classList.contains("open") &&
        !sidebar.contains(event.target) &&
        !menuBtn?.contains(event.target)
    ) {
        sidebar.classList.remove("open");
    }
});

const startButton = document.getElementById("startTask");
const output = document.getElementById("output");
const activeCount = document.getElementById("activeCount");

startButton?.addEventListener("click", async () => {
    startButton.disabled = true;
    output.textContent = "جاري بدء المهمة...";

    try {
        const response = await fetch("/api/tasks", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({})
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "حدث خطأ");
        }

        output.textContent = "تم إنشاء المهمة: " + data.task_id;
        monitorTask(data.task_id);

    } catch (error) {
        output.textContent = "خطأ: " + error.message;
        startButton.disabled = false;
    }
});

async function monitorTask(taskId) {
    try {
        const response = await fetch(`/api/tasks/${taskId}`);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "تعذر متابعة المهمة");
        }

        const task = data.task;

        output.textContent =
            `رقم المهمة: ${taskId}\n` +
            `الحالة: ${task.status}\n` +
            `التقدم: ${task.progress ?? 0}%`;

        if (["completed", "failed", "stopped"].includes(task.status)) {
            startButton.disabled = false;
            return;
        }

        setTimeout(() => monitorTask(taskId), 2000);

    } catch (error) {
        output.textContent += "\nتعذر تحديث الحالة: " + error.message;
        startButton.disabled = false;
    }
}
