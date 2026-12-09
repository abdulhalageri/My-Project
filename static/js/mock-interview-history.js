
document.querySelectorAll('.delete-form').forEach(form => {
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        if (!confirm('Are you sure you want to permanently delete this record?')) return;
        
        const row = form.closest('tr');
        const url = form.getAttribute('action');
        const csrfToken = form.querySelector('[name=csrfmiddlewaretoken]').value;
        
        try {
            const response = await fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });
            
            const data = await response.json();
            
            if (data.status === 'success') {
                // Smooth remove
                row.style.transition = 'all 0.5s ease';
                row.style.opacity = '0';
                row.style.transform = 'translateX(20px)';
                setTimeout(() => row.remove(), 500);
            } else {
                alert('Error: ' + data.message);
            }
        } catch (err) {
            console.error('Delete error:', err);
            alert('Failed to delete the record. Please try again.');
        }
    });
});
