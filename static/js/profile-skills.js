document.addEventListener("DOMContentLoaded", function () {

    const container = document.getElementById("skillsAutocomplete");
    const originalWrapper = document.getElementById("originalSkillsField");
    const selectedContainer = document.getElementById("selectedSkills");
    const searchWrapper = document.getElementById("skillsSearch");
    const searchInput = document.getElementById("skillSearchInput");
    const suggestions = document.getElementById("skillSuggestions");

    if (!container || !originalWrapper || !selectedContainer ||
        !searchWrapper || !searchInput || !suggestions) {
        return;
    }

    const originalField = originalWrapper.querySelector("textarea, input");
    const form = container.closest("form");

    if (!originalField || !form) return;

    // ==========================================
    // IT AND PROFESSIONAL SKILLS DATABASE
    // ==========================================

    const skillList = [...new Set([

        // Programming Languages
        "Python", "Java", "C", "C++", "C#", "JavaScript",
        "TypeScript", "PHP", "Ruby", "Go", "Rust", "Kotlin",
        "Swift", "Scala", "R", "MATLAB", "Perl", "Dart",
        "Lua", "Haskell", "Elixir", "Erlang", "Groovy",
        "Visual Basic", "VB.NET", "Assembly Language",
        "Objective-C", "COBOL", "Fortran", "Julia",
        "Bash", "Shell Scripting", "PowerShell",
        "Solidity", "ABAP", "F#", "Clojure",

        // Frontend Development
        "HTML", "HTML5", "CSS", "CSS3", "SASS", "SCSS",
        "LESS", "Tailwind CSS", "Bootstrap", "Material UI",
        "Chakra UI", "Ant Design", "React", "React.js",
        "Angular", "AngularJS", "Vue.js", "Next.js",
        "Nuxt.js", "Svelte", "SvelteKit", "jQuery",
        "Redux", "Redux Toolkit", "Zustand", "MobX",
        "Webpack", "Vite", "Babel", "Parcel", "ESLint",
        "Prettier", "Responsive Web Design",
        "Web Accessibility", "DOM Manipulation",
        "AJAX", "JSON", "XML", "Web Components",
        "Progressive Web Apps", "Astro", "Gatsby",
        "Frontend Development", "Web Development",

        // Backend Development
        "Django", "Django REST Framework", "Flask",
        "FastAPI", "Node.js", "Express.js", "NestJS",
        "Spring", "Spring Boot", "Spring MVC",
        "Spring Security", "Spring Data JPA",
        "Hibernate", "Java EE", "JSP", "Servlets",
        "ASP.NET", "ASP.NET Core", ".NET", ".NET Core",
        "Entity Framework", "Laravel", "CodeIgniter",
        "Symfony", "Ruby on Rails", "Gin", "Fiber",
        "REST API", "RESTful APIs", "GraphQL", "gRPC",
        "SOAP", "WebSockets", "Microservices",
        "API Development", "API Integration",
        "API Gateway", "JWT", "OAuth", "OAuth 2.0",
        "OpenID Connect", "Authentication",
        "Authorization", "Backend Development",
        "Full Stack Development", "MERN Stack",
        "MEAN Stack", "LAMP Stack", "WAMP Stack",

        // Database Technologies
        "SQL", "MySQL", "PostgreSQL", "SQLite",
        "Microsoft SQL Server", "Oracle Database",
        "MongoDB", "Redis", "MariaDB", "Cassandra",
        "CouchDB", "Couchbase", "DynamoDB",
        "Firebase", "Firestore", "Supabase",
        "Neo4j", "Elasticsearch", "OpenSearch",
        "Snowflake", "BigQuery", "Amazon Redshift",
        "IBM Db2", "PL/SQL", "T-SQL", "NoSQL",
        "Database Management", "Database Design",
        "Database Administration", "Data Modeling",
        "Database Normalization", "Query Optimization",
        "Stored Procedures", "Database Indexing",
        "Database Migration", "ORM", "Prisma",
        "SQLAlchemy", "Sequelize", "Mongoose",
        "TypeORM", "Drizzle ORM",

        // Artificial Intelligence and Machine Learning
        "Artificial Intelligence", "Machine Learning",
        "Deep Learning", "Generative AI",
        "Natural Language Processing", "Computer Vision",
        "Reinforcement Learning", "Supervised Learning",
        "Unsupervised Learning", "Transfer Learning",
        "Neural Networks", "CNN", "RNN", "LSTM",
        "Transformers", "Large Language Models",
        "Prompt Engineering", "RAG", "AI Agents",
        "Agentic AI", "LangChain", "LangGraph",
        "LlamaIndex", "Hugging Face", "OpenAI API",
        "Gemini API", "TensorFlow", "PyTorch",
        "Keras", "Scikit-learn", "XGBoost",
        "LightGBM", "CatBoost", "OpenCV", "MediaPipe",
        "YOLO", "NLTK", "spaCy", "BERT", "GPT",
        "Speech Recognition", "Text-to-Speech",
        "Sentiment Analysis", "Image Classification",
        "Object Detection", "Recommendation Systems",
        "Feature Engineering", "Model Evaluation",
        "Hyperparameter Tuning", "MLOps", "MLflow",
        "Vector Databases", "Pinecone", "ChromaDB",
        "FAISS", "Weaviate", "Qdrant", "Ollama",
        "Fine-Tuning", "LoRA", "PEFT", "ONNX",
        "AI Ethics", "Responsible AI",

        // Data Science and Analytics
        "Data Science", "Data Analysis",
        "Data Analytics", "Business Analytics",
        "Pandas", "NumPy", "SciPy", "Matplotlib",
        "Seaborn", "Plotly", "Statsmodels",
        "Power BI", "Tableau", "Microsoft Excel",
        "Advanced Excel", "Power Query", "DAX",
        "Pivot Tables", "Google Sheets",
        "Looker", "Looker Studio", "QlikView",
        "Qlik Sense", "SAS", "SPSS", "Statistics",
        "Probability", "Data Visualization",
        "Data Cleaning", "Data Wrangling",
        "Exploratory Data Analysis",
        "Predictive Analytics", "Regression Analysis",
        "Time Series Analysis", "A/B Testing",
        "Hypothesis Testing", "Jupyter Notebook",
        "Google Colab", "Databricks", "KNIME",
        "Alteryx", "Business Intelligence",

        // Big Data and Data Engineering
        "Big Data", "Data Engineering", "Hadoop",
        "Apache Spark", "PySpark", "Apache Kafka",
        "Apache Airflow", "Apache Flink",
        "Apache Hive", "Apache HBase", "Apache Beam",
        "Apache NiFi", "Apache Storm",
        "ETL", "ELT", "Data Pipelines",
        "Data Warehousing", "Data Lakes",
        "Data Lakehouse", "Delta Lake",
        "Apache Iceberg", "Apache Hudi",
        "dbt", "Talend", "Informatica",
        "Azure Data Factory", "AWS Glue",
        "Data Governance", "Data Quality",
        "Data Integration", "Data Architecture",

        // Cloud Computing
        "Cloud Computing", "AWS", "Microsoft Azure",
        "Google Cloud", "Oracle Cloud",
        "IBM Cloud", "DigitalOcean", "Heroku",
        "Render", "Vercel", "Netlify", "Railway",
        "Amazon EC2", "Amazon S3", "AWS Lambda",
        "Amazon RDS", "Amazon ECS", "Amazon EKS",
        "AWS IAM", "AWS CloudFormation",
        "Amazon CloudWatch", "Amazon CloudFront",
        "Amazon Route 53", "Amazon SQS", "Amazon SNS",
        "AWS API Gateway", "AWS Fargate",
        "Azure DevOps", "Azure Functions",
        "Azure Virtual Machines", "Azure Blob Storage",
        "Azure Kubernetes Service", "Azure SQL",
        "Google Compute Engine", "Google Cloud Run",
        "Google Kubernetes Engine", "Cloud Storage",
        "Serverless Computing", "Cloud Architecture",
        "Cloud Security", "Cloud Migration",
        "Cloud Infrastructure", "FinOps",

        // DevOps and Infrastructure
        "DevOps", "DevSecOps", "GitOps",
        "Docker", "Docker Compose", "Kubernetes",
        "Helm", "OpenShift", "Jenkins",
        "GitHub Actions", "GitLab CI/CD",
        "CircleCI", "Travis CI", "Argo CD",
        "Terraform", "Ansible", "Puppet",
        "Chef", "Pulumi", "Vagrant",
        "CI/CD", "Infrastructure as Code",
        "Nginx", "Apache HTTP Server",
        "HAProxy", "Traefik", "Gunicorn",
        "Uvicorn", "Prometheus", "Grafana",
        "Datadog", "New Relic", "Splunk",
        "ELK Stack", "Logstash", "Kibana",
        "OpenTelemetry", "Site Reliability Engineering",
        "Load Balancing", "Monitoring",
        "Incident Management", "Release Management",
        "Linux Administration", "System Administration",
        "Configuration Management",

        // Software Testing and Quality Assurance
        "Software Testing", "Manual Testing",
        "Automation Testing", "Quality Assurance",
        "Quality Engineering", "Selenium",
        "Playwright", "Cypress", "Puppeteer",
        "Appium", "Postman", "Newman",
        "REST Assured", "SoapUI", "JMeter",
        "LoadRunner", "k6", "Locust",
        "JUnit", "TestNG", "Pytest", "Unittest",
        "Jest", "Vitest", "Mocha", "Chai",
        "Cucumber", "Robot Framework",
        "Unit Testing", "Integration Testing",
        "System Testing", "Regression Testing",
        "Smoke Testing", "Sanity Testing",
        "Performance Testing", "Load Testing",
        "Stress Testing", "Security Testing",
        "API Testing", "Mobile Testing",
        "Functional Testing", "UAT",
        "Test Case Design", "Test Planning",
        "Bug Tracking", "TDD", "BDD",

        // Cybersecurity
        "Cybersecurity", "Information Security",
        "Network Security", "Application Security",
        "Web Security", "Cloud Security",
        "Endpoint Security", "Ethical Hacking",
        "Penetration Testing", "Vulnerability Assessment",
        "Security Operations", "SOC",
        "SIEM", "SOAR", "Digital Forensics",
        "Incident Response", "Threat Intelligence",
        "Threat Modeling", "Malware Analysis",
        "Cryptography", "Encryption", "OWASP",
        "Burp Suite", "Wireshark", "Nmap",
        "Metasploit", "Kali Linux", "Nessus",
        "Firewalls", "IDS", "IPS", "VPN",
        "Identity and Access Management",
        "Zero Trust Security", "Risk Management",
        "Security Compliance", "ISO 27001",
        "GDPR", "Security Auditing",

        // Networking and Operating Systems
        "Networking", "Computer Networks",
        "TCP/IP", "DNS", "DHCP", "HTTP",
        "HTTPS", "FTP", "SSH", "SMTP",
        "LAN", "WAN", "VLAN", "Subnetting",
        "Routing", "Switching", "Cisco Networking",
        "Network Administration",
        "Network Troubleshooting",
        "Linux", "Ubuntu", "Debian", "Red Hat",
        "CentOS", "Fedora", "Unix", "Windows",
        "Windows Server", "macOS",
        "Active Directory", "LDAP",
        "VMware", "VirtualBox", "Hyper-V",
        "Virtualization", "WSL",
        "Operating Systems",

        // Mobile App Development
        "Android Development", "iOS Development",
        "Mobile App Development", "Android Studio",
        "Xcode", "Flutter", "React Native",
        "Ionic", "Capacitor", "Cordova",
        "Jetpack Compose", "SwiftUI", "UIKit",
        "Android SDK", "Android Jetpack",
        "Room Database", "Retrofit", "Gradle",
        "Mobile UI Design", "Mobile App Testing",
        "Firebase Cloud Messaging",

        // UI and UX Design
        "UI Design", "UX Design", "UI/UX Design",
        "Figma", "Adobe XD", "Sketch",
        "Adobe Photoshop", "Adobe Illustrator",
        "Adobe InDesign", "Canva", "Framer",
        "Wireframing", "Prototyping",
        "Interaction Design", "Visual Design",
        "Design Systems", "User Research",
        "Usability Testing", "User Experience",
        "Information Architecture",
        "Graphic Design", "Product Design",
        "Human Computer Interaction",

        // Enterprise Software and ERP
        "SAP", "SAP ABAP", "SAP FICO",
        "SAP MM", "SAP SD", "SAP HANA",
        "SAP S/4HANA", "SAP Basis", "SAP BW",
        "SAP SuccessFactors", "SAP BTP",
        "Salesforce", "Salesforce CRM",
        "Salesforce Apex", "Salesforce Lightning",
        "Salesforce Administration",
        "ServiceNow", "ServiceNow Development",
        "ServiceNow Administration",
        "Oracle ERP", "Oracle Fusion",
        "Oracle E-Business Suite",
        "Microsoft Dynamics 365",
        "Microsoft Power Platform", "Power Apps",
        "Power Automate", "SharePoint",
        "Workday", "PeopleSoft", "NetSuite",
        "Odoo", "ERP", "CRM", "ITSM",
        "ITIL", "Robotic Process Automation",
        "UiPath", "Automation Anywhere", "Blue Prism",

        // Version Control and Developer Tools
        "Git", "GitHub", "GitLab", "Bitbucket",
        "SVN", "Visual Studio Code",
        "Visual Studio", "IntelliJ IDEA",
        "PyCharm", "Eclipse", "NetBeans",
        "Vim", "Neovim", "Maven", "npm",
        "Yarn", "pnpm", "pip", "Poetry",
        "Conda", "Make", "CMake",
        "Chrome DevTools", "Debugging",
        "Code Review", "Technical Documentation",
        "Software Documentation",

        // Computer Science Fundamentals
        "Data Structures", "Algorithms",
        "Data Structures and Algorithms",
        "Object-Oriented Programming",
        "Object-Oriented Design",
        "Functional Programming",
        "Dynamic Programming", "Recursion",
        "Competitive Programming",
        "Problem Solving", "Design Patterns",
        "SOLID Principles", "Clean Code",
        "System Design", "Software Architecture",
        "Distributed Systems", "Computer Architecture",
        "Database Management Systems",
        "Software Engineering", "SDLC",
        "Multithreading", "Concurrency",
        "Parallel Programming",
        "Memory Management", "Complexity Analysis",

        // Embedded Systems and IoT
        "Embedded Systems", "Embedded C",
        "Internet of Things", "IoT",
        "Arduino", "Raspberry Pi", "ESP32",
        "STM32", "Microcontrollers",
        "Microprocessors", "RTOS", "FreeRTOS",
        "MQTT", "Firmware Development",
        "PCB Design", "Verilog", "VHDL",
        "FPGA", "Digital Electronics",
        "Robotics", "ROS", "ROS 2",
        "Sensor Integration", "Edge Computing",
        "CAN Bus", "UART", "SPI", "I2C",

        // Blockchain and Web3
        "Blockchain", "Web3", "Ethereum",
        "Smart Contracts", "Hardhat",
        "Foundry", "Truffle", "Ganache",
        "Web3.js", "Ethers.js",
        "Hyperledger Fabric",
        "Decentralized Applications",
        "IPFS", "Solana",

        // Game Development and AR/VR
        "Game Development", "Unity",
        "Unreal Engine", "Godot", "Blender",
        "3D Modeling", "OpenGL", "DirectX",
        "Vulkan", "Three.js", "WebGL",
        "Augmented Reality", "Virtual Reality",
        "Mixed Reality", "ARCore", "ARKit",
        "Game Design", "Computer Graphics",

        // Project and Product Management
        "Project Management", "Product Management",
        "Agile", "Scrum", "Kanban",
        "Waterfall", "Jira", "Confluence",
        "Trello", "Asana", "Notion",
        "Microsoft Project", "Sprint Planning",
        "Requirements Gathering",
        "Business Analysis", "Product Roadmapping",
        "Stakeholder Management",
        "Process Improvement", "Lean",
        "Six Sigma", "Risk Assessment",

        // IT Support
        "IT Support", "Technical Support",
        "Desktop Support", "Help Desk",
        "Troubleshooting", "Hardware Troubleshooting",
        "Software Troubleshooting",
        "Remote Desktop", "Ticket Management",
        "IT Asset Management", "Microsoft 365",
        "Google Workspace", "Microsoft Intune",
        "SCCM", "Technical Training",

        // Digital and Professional Skills
        "Digital Marketing", "SEO", "SEM",
        "Google Analytics", "Google Ads",
        "Content Writing", "Technical Writing",
        "Email Marketing", "Social Media Marketing",
        "Microsoft Word", "Microsoft PowerPoint",
        "Communication Skills", "Verbal Communication",
        "Written Communication", "Leadership",
        "Teamwork", "Time Management",
        "Critical Thinking", "Analytical Thinking",
        "Decision Making", "Adaptability",
        "Creativity", "Public Speaking",
        "Presentation Skills", "Active Listening",
        "Attention to Detail", "Collaboration",
        "Conflict Resolution", "Negotiation",
        "Interpersonal Skills", "Self Motivation",
        "Emotional Intelligence", "Work Ethics",
        "Customer Service", "Research Skills"

    ])];

    // ==========================================
    // SKILLS AUTOCOMPLETE LOGIC
    // ==========================================

    const normalize = value => value.trim().toLowerCase();

    let selectedSkills = [];
    let activeIndex = -1;

    // Load previously saved skills
    originalField.value.split(",").forEach(function (value) {

        const skill = value.trim();

        if (skill && !selectedSkills.some(
            item => normalize(item) === normalize(skill)
        )) {
            selectedSkills.push(skill);
        }

    });

    // Synchronize with original Django field
    function syncOriginalField() {
        originalField.value = selectedSkills.join(", ");
    }

    // ==========================================
    // RENDER SELECTED SKILL BADGES
    // ==========================================

    function renderSelectedSkills() {

        selectedContainer.replaceChildren();

        selectedSkills.forEach(function (skill, index) {

            const tag = document.createElement("span");
            tag.className = "ph-skill-tag";

            const label = document.createElement("span");
            label.textContent = skill;

            const removeButton = document.createElement("button");

            removeButton.type = "button";
            removeButton.className = "ph-skill-remove";
            removeButton.textContent = "×";

            removeButton.setAttribute(
                "aria-label",
                "Remove " + skill
            );

            removeButton.addEventListener("click", function () {

                selectedSkills.splice(index, 1);

                syncOriginalField();
                renderSelectedSkills();
                renderSuggestions();

                searchInput.focus();

            });

            tag.append(label, removeButton);

            selectedContainer.appendChild(tag);

        });

        selectedContainer.hidden = selectedSkills.length === 0;

    }

    // ==========================================
    // ADD SKILL
    // ==========================================

    function addSkill(value) {

        let skill = value.trim();

        if (!skill) return;

        const existingSkill = skillList.find(
            item => normalize(item) === normalize(skill)
        );

        if (existingSkill) {
            skill = existingSkill;
        }

        const duplicate = selectedSkills.some(
            item => normalize(item) === normalize(skill)
        );

        if (!duplicate) {
            selectedSkills.push(skill);
        }

        syncOriginalField();
        renderSelectedSkills();

        searchInput.value = "";

        closeSuggestions();
        searchInput.focus();

    }

    // ==========================================
    // CLOSE SUGGESTIONS
    // ==========================================

    function closeSuggestions() {

        suggestions.hidden = true;

        searchInput.setAttribute(
            "aria-expanded",
            "false"
        );

        activeIndex = -1;

    }

    // ==========================================
    // CREATE SUGGESTION OPTION
    // ==========================================

    function createOption(skill, isCustom = false) {

        const button = document.createElement("button");

        button.type = "button";
        button.className = "ph-skill-option";

        if (isCustom) {
            button.classList.add("ph-skill-custom");
        }

        const text = document.createElement("span");

        text.textContent = isCustom
            ? 'Add "' + skill + '"'
            : skill;

        const icon = document.createElement("iconify-icon");

        icon.setAttribute("icon", "lucide:plus");
        icon.setAttribute("aria-hidden", "true");

        button.append(text, icon);

        button.addEventListener("click", function () {
            addSkill(skill);
        });

        suggestions.appendChild(button);

    }

    // ==========================================
    // FILTER AND DISPLAY SUGGESTIONS
    // ==========================================

    function renderSuggestions() {

        const query = searchInput.value.trim();
        const normalizedQuery = normalize(query);

        suggestions.replaceChildren();

        activeIndex = -1;

        if (!query) {

            closeSuggestions();

            return;

        }

        const matches = skillList.filter(function (skill) {

            const alreadySelected = selectedSkills.some(
                item => normalize(item) === normalize(skill)
            );

            return !alreadySelected &&
                normalize(skill).includes(normalizedQuery);

        }).sort(function (a, b) {

            const aStarts = normalize(a).startsWith(normalizedQuery);
            const bStarts = normalize(b).startsWith(normalizedQuery);

            return Number(bStarts) - Number(aStarts) ||
                a.localeCompare(b);

        }).slice(0, 8);

        matches.forEach(function (skill) {
            createOption(skill);
        });

        const exactMatch = skillList.some(
            skill => normalize(skill) === normalizedQuery
        );

        const alreadySelected = selectedSkills.some(
            skill => normalize(skill) === normalizedQuery
        );

        // Allow custom skills
        if (!exactMatch && !alreadySelected) {
            createOption(query, true);
        }

        suggestions.hidden = suggestions.children.length === 0;

        searchInput.setAttribute(
            "aria-expanded",
            String(!suggestions.hidden)
        );

    }

    // ==========================================
    // KEYBOARD NAVIGATION
    // ==========================================

    function updateActiveOption(options) {

        options.forEach(function (option, index) {

            option.classList.toggle(
                "is-active",
                index === activeIndex
            );

        });

        if (options[activeIndex]) {

            options[activeIndex].scrollIntoView({
                block: "nearest"
            });

        }

    }

    // ==========================================
    // SEARCH INPUT EVENTS
    // ==========================================

    searchInput.addEventListener("input", function () {

        // Support comma-separated pasted skills
        if (searchInput.value.includes(",")) {

            const parts = searchInput.value.split(",");
            const remaining = parts.pop();

            parts.forEach(addSkill);

            searchInput.value = remaining;

        }

        renderSuggestions();

    });

    searchInput.addEventListener(
        "focus",
        renderSuggestions
    );

    searchInput.addEventListener("keydown", function (event) {

        if (event.isComposing) return;

        const options = suggestions.hidden
            ? []
            : Array.from(
                suggestions.querySelectorAll(".ph-skill-option")
            );

        // Arrow Down
        if (event.key === "ArrowDown" && options.length) {

            event.preventDefault();

            activeIndex = (activeIndex + 1) % options.length;

            updateActiveOption(options);

        }

        // Arrow Up
        else if (event.key === "ArrowUp" && options.length) {

            event.preventDefault();

            activeIndex = activeIndex <= 0
                ? options.length - 1
                : activeIndex - 1;

            updateActiveOption(options);

        }

        // Enter
        else if (event.key === "Enter") {

            event.preventDefault();

            if (options[activeIndex]) {

                options[activeIndex].click();

            } else {

                addSkill(searchInput.value);

            }

        }

        // Comma
        else if (event.key === ",") {

            event.preventDefault();

            addSkill(searchInput.value);

        }

        // Escape
        else if (event.key === "Escape") {

            closeSuggestions();

        }

        // Backspace removes last skill
        else if (
            event.key === "Backspace" &&
            !searchInput.value &&
            selectedSkills.length
        ) {

            selectedSkills.pop();

            syncOriginalField();
            renderSelectedSkills();

        }

    });

    // ==========================================
    // CLOSE DROPDOWN ON OUTSIDE CLICK
    // ==========================================

    document.addEventListener("click", function (event) {

        if (!container.contains(event.target)) {

            closeSuggestions();

        }

    });

    container.addEventListener("focusout", function (event) {

        if (!container.contains(event.relatedTarget)) {

            closeSuggestions();

        }

    });

    // ==========================================
    // FORM SUBMISSION
    // ==========================================

    form.addEventListener("submit", function () {

        // Save any remaining typed skills
        if (searchInput.value.trim()) {

            searchInput.value.split(",").forEach(addSkill);

        }

        syncOriginalField();

    });

    // ==========================================
    // INITIALIZE AUTOCOMPLETE
    // ==========================================

    renderSelectedSkills();

    if (originalField.required) {

        originalField.required = false;

    }

    originalWrapper.hidden = true;
    searchWrapper.hidden = false;

    const originalLabel = container.parentElement.querySelector(
        "label"
    );

    if (originalLabel) {

        originalLabel.htmlFor = searchInput.id;

    }

});