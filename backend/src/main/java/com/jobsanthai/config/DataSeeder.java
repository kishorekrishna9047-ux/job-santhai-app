package com.jobsanthai.config;

import com.jobsanthai.entity.Job;
import com.jobsanthai.repository.JobRepository;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;

import java.util.List;

@Component
public class DataSeeder implements CommandLineRunner {

    private final JobRepository jobRepository;

    public DataSeeder(JobRepository jobRepository) {
        this.jobRepository = jobRepository;
    }

    @Override
    public void run(String... args) {
        if (jobRepository.count() > 0) {
            return;
        }

        List<Job> jobs = List.of(
                createJob("Junior Flutter Developer", "Cauvery Tech Solutions", "flutter developer, mobile app, app developer",
                        "Trichy", "Flutter, Dart, REST API, Firebase", "Fresher", "full-time", 15000, 22000, "fresher",
                        "Build cross-platform mobile apps for local businesses in Trichy."),
                createJob("Java Spring Boot Trainee", "Rockfort Software Labs", "java developer, backend developer, software engineer",
                        "Trichy", "Java, Spring Boot, MySQL, REST API", "Fresher", "full-time", 16000, 24000, "fresher",
                        "Entry-level backend developer role with mentorship."),
                createJob("Flutter App Intern", "Srirangam Digital Studio", "flutter intern, mobile intern, software intern",
                        "Trichy", "Flutter, Dart, Git, UI", "Fresher", "internship", 8000, 12000, "internship",
                        "3-month paid internship building Android/iOS screens."),
                createJob("Part-Time Data Entry Executive", "Thillai Retail Hub", "data entry, computer operator, back office",
                        "Trichy", "Excel, Typing, MS Office, Tamil Typing", "Fresher", "part-time", 9000, 13000, "part-time",
                        "Morning or evening 4-hour shift for billing and inventory records."),
                createJob("Customer Support Associate (Tamil/English)", "Kaveri Connect BPO", "customer support, telecaller, voice process",
                        "Trichy", "Tamil, English, Communication, CRM", "Fresher", "full-time", 12000, 18000, "fresher",
                        "Handle inbound customer queries in Tamil and English."),
                createJob("Accounts & Tally Assistant", "Chola Traders", "accountant, tally, billing executive",
                        "Thanjavur", "Tally, GST, Excel, Accounting", "0-1 years", "full-time", 13000, 18000, "full-time",
                        "Manage daily invoices, GST filing, and ledger entries."),
                createJob("Part-Time Delivery Coordinator", "Delta Fresh Mart", "delivery, logistics, coordinator",
                        "Thanjavur", "Driving, Route Planning, Tamil, Smartphone", "Fresher", "part-time", 10000, 14000, "part-time",
                        "Coordinate morning grocery deliveries across Thanjavur."),
                createJob("Web Development Intern", "Brihadeeswarar Web Works", "web developer, frontend, react, html",
                        "Thanjavur", "HTML, CSS, JavaScript, React", "Fresher", "internship", 7500, 11000, "internship",
                        "Build responsive business websites for regional clients."),
                createJob("Junior Textile CAD Designer", "Karur Looms Exports", "designer, cad, textile designer",
                        "Karur", "AutoCAD, CorelDRAW, Photoshop, Design", "Fresher", "full-time", 14000, 20000, "fresher",
                        "Create home-textile patterns and export specification sheets."),
                createJob("IT Support Technician", "Amaravathi Systems", "it support, hardware, technician, network",
                        "Karur", "Hardware, Networking, Windows, Troubleshooting", "0-2 years", "full-time", 14000, 19000, "full-time",
                        "Maintain office desktops, printers, and local Wi-Fi networks."),
                createJob("Part-Time Tuition & Lab Assistant", "Pudukkottai Skill Academy", "tutor, trainer, lab assistant",
                        "Pudukkottai", "Teaching, Computer Basics, Python, Communication", "Fresher", "part-time", 8500, 12000, "part-time",
                        "Assist college students in evening computer lab sessions."),
                createJob("Sales & Marketing Executive", "Vaigai Agro Tech", "sales, marketing, field executive",
                        "Madurai", "Sales, Communication, Tamil, Two Wheeler", "0-1 years", "full-time", 15000, 23000, "full-time",
                        "Promote agri-tech products to dealers around Madurai."),
                createJob("Android & Kotlin Intern", "Meenakshi App Craft", "android developer, mobile developer, intern",
                        "Madurai", "Android, Kotlin, Java, REST API", "Fresher", "internship", 9000, 13000, "internship",
                        "Paid internship working on consumer Android apps."),
                createJob("Digital Marketing Assistant", "Trichy Growth Media", "digital marketing, social media, seo",
                        "Trichy", "Social Media, Canva, SEO, Content Writing", "Fresher", "part-time", 10000, 15000, "part-time",
                        "Create reels, posts, and local ad campaigns."),
                createJob("Junior QA Tester", "BHEL Ancillary Tech", "qa tester, software tester, testing",
                        "Trichy", "Manual Testing, SQL, Bug Tracking, API Testing", "Fresher", "full-time", 15000, 21000, "fresher",
                        "Test web and mobile releases before client delivery.")
        );

        jobRepository.saveAll(jobs);
    }

    private Job createJob(
            String title, String company, String roleKeywords, String city,
            String requiredSkills, String minExperience, String shift,
            int salaryMin, int salaryMax, String jobType, String description) {
        Job job = new Job();
        job.setTitle(title);
        job.setCompany(company);
        job.setRoleKeywords(roleKeywords);
        job.setCity(city);
        job.setRequiredSkills(requiredSkills);
        job.setMinExperience(minExperience);
        job.setShift(shift);
        job.setSalaryMin(salaryMin);
        job.setSalaryMax(salaryMax);
        job.setJobType(jobType);
        job.setDescription(description);
        return job;
    }
}
