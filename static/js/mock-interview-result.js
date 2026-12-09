
    window.addEventListener('DOMContentLoaded', () => {

        // Video playback error handling
        const video = document.getElementById('sessionRecording');
        const videoError = document.getElementById('videoError');

        if (video && videoError) {

            video.addEventListener('error', () => {

                videoError.classList.remove('hidden');

                console.error(
                    'Interview video loading failed.'
                );

            }, true);

        }

        // Score ring animation
        const scoreElement = document.getElementById('overallScore');
        const scoreBar = document.getElementById('scoreBar');

        if (scoreElement && scoreBar) {

            const rawScore = Number(scoreElement.dataset.score) || 0;

            const score = Math.max(
                0,
                Math.min(100, rawScore)
            );

            const circumference = 2 * Math.PI * 120;

            const offset =
                circumference -
                (circumference * score) / 100;

            scoreBar.style.strokeDasharray = circumference;
            scoreBar.style.strokeDashoffset = circumference;

            setTimeout(() => {

                scoreBar.style.strokeDashoffset = offset;

            }, 300);

        }

    });
