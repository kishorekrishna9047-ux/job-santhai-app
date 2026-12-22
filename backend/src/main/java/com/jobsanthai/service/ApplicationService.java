package com.jobsanthai.service;

import com.jobsanthai.dto.ApplyAllResponse;
import com.jobsanthai.dto.SuggestedJobDto;
import com.jobsanthai.entity.Application;
import com.jobsanthai.entity.Job;
import com.jobsanthai.entity.User;
import com.jobsanthai.repository.ApplicationRepository;
import com.jobsanthai.repository.JobRepository;
import com.jobsanthai.repository.UserRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.List;

@Service
public class ApplicationService {

    private final UserRepository userRepository;
    private final JobRepository jobRepository;
    private final ApplicationRepository applicationRepository;
    private final JobMatchingService jobMatchingService;

    public ApplicationService(
            UserRepository userRepository,
            JobRepository jobRepository,
            ApplicationRepository applicationRepository,
            JobMatchingService jobMatchingService) {
        this.userRepository = userRepository;
        this.jobRepository = jobRepository;
        this.applicationRepository = applicationRepository;
        this.jobMatchingService = jobMatchingService;
    }

    @Transactional
    public ApplyAllResponse applyAll(String userEmail, List<Long> requestedJobIds, String language) {
        User user = userRepository.findByEmail(userEmail.toLowerCase())
                .orElseThrow(() -> new IllegalArgumentException("User not found"));

        List<Long> targetIds = (requestedJobIds == null || requestedJobIds.isEmpty())
                ? jobMatchingService.getTopSuggestedJobs(userEmail).stream()
                        .map(SuggestedJobDto::getId)
                        .toList()
                : requestedJobIds;

        List<Long> appliedIds = new ArrayList<>();
        List<Long> skippedIds = new ArrayList<>();

        for (Long jobId : targetIds) {
            if (applicationRepository.existsByUserIdAndJobId(user.getId(), jobId)) {
                skippedIds.add(jobId);
                continue;
            }
            Job job = jobRepository.findById(jobId)
                    .orElseThrow(() -> new IllegalArgumentException("Job not found: " + jobId));

            Application app = new Application();
            app.setUser(user);
            app.setJob(job);
            app.setStatus("APPLIED");
            applicationRepository.save(app);
            appliedIds.add(jobId);
        }

        boolean ta = "ta".equalsIgnoreCase(language);
        String msg;
        if (ta) {
            msg = String.format("%d வேலைகளுக்கு விண்ணப்பிக்கப்பட்டது. (%d ஏற்கனவே விண்ணப்பிக்கப்பட்டவை தவிர்க்கப்பட்டன.)",
                    appliedIds.size(), skippedIds.size());
        } else {
            msg = String.format("Applied to %d job(s). (%d already applied skipped.)",
                    appliedIds.size(), skippedIds.size());
        }

        return new ApplyAllResponse(appliedIds.size(), skippedIds.size(), appliedIds, skippedIds, msg);
    }
}
