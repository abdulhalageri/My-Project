
    const input = document.getElementById('resumeInput');
    const dropZone = document.getElementById('dropZone');
    const fileChosen = document.getElementById('fileChosen');
    const fileName = document.getElementById('fileName');

    input.addEventListener('change', () => {
        if (input.files.length) {
            fileName.textContent = input.files[0].name;
            fileChosen.classList.remove('hidden');
        }
    });

    ['dragover', 'dragleave', 'drop'].forEach(evt => {
        dropZone.addEventListener(evt, e => {
            e.preventDefault();
            if (evt === 'dragover') dropZone.classList.add('bg-white/[0.08]', 'border-[#ef233c]');
            else dropZone.classList.remove('bg-white/[0.08]', 'border-[#ef233c]');
        });
    });

    document.getElementById('uploadForm').addEventListener('submit', () => {
        document.getElementById('loadingOverlay').classList.replace('hidden', 'flex');
    });

    // AJAX Delete Handler for Resume History
    document.querySelectorAll('.delete-resume-form').forEach(form => {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            
            if (!confirm('Are you sure you want to delete this analysis?')) return;
            
            const card = form.closest('.glass-card'); // The specific card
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
                    card.style.transition = 'all 0.5s ease';
                    card.style.opacity = '0';
                    card.style.transform = 'scale(0.9)';
                    setTimeout(() => card.remove(), 500);
                } else {
                    alert('Error: ' + data.message);
                }
            } catch (err) {
                console.error('Delete error:', err);
                alert('Failed to delete the record.');
            }
        });
    });
